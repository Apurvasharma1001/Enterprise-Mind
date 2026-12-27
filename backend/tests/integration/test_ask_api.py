import json
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import aclosing
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response
from neo4j import AsyncDriver
from qdrant_client import AsyncQdrantClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.fixed_replies import NOT_IN_SCOPE
from app.agents.workflow import COLLECTING_STEPS, Connections
from app.analysis.chunker import Chunk, ChunkKind
from app.api.ask import (
    FAILED_EVENT,
    NOT_FINISHED,
    SOURCES_EVENT,
    STARTED_EVENT,
    STATEMENT_EVENT,
    TEXT_MAX_LENGTH,
    AskRequest,
    answer_question,
    log_evidence,
    store_question,
)
from app.api.dependencies import get_answer_connections
from app.auth.access_scope import resolve_access_scope
from app.db.models import (
    AnswerCitation,
    AuditEntry,
    ChatMessage,
    Project,
    Repository,
    Role,
    Team,
    User,
)
from app.knowledge.vector_writer import ChunkIndex
from app.llm.ollama_client import OllamaClient
from app.retrieval.evidence_pack import EvidenceItem
from app.retrieval.model_service_client import ModelServiceClient
from app.retrieval.vector_search import ChunkSearch
from tests.fake_ollama import FakeOllama, in_full, plan, reply, say

pytestmark = pytest.mark.anyio

type AuthHeader = Callable[[User], dict[str, str]]
type Connect = Callable[[OllamaClient], Connections]
type AskAs = Callable[..., Awaitable[Response]]

SYNCED_SHA = "4f2a9c1"
QUESTION = "Who works on the deploy pipeline?"
PLAN = plan("people", "Deploy Pipeline")
ROHAN_IS_A_MEMBER = say("Rohan Das is a declared member.", "E2")
ANSWER = reply(ROHAN_IS_A_MEMBER)
# Nothing listens on this port.
CLOSED_URL = "http://localhost:1"


@pytest.fixture(autouse=True)
def synced_repositories(linked_repositories: dict[str, Repository]) -> dict[str, Repository]:
    """Three teams have a project with one repository each. Rohan's is Deploy Pipeline."""
    for repository in linked_repositories.values():
        repository.last_synced_sha = SYNCED_SHA
        repository.last_synced_at = datetime(2026, 12, 23, 9, tzinfo=UTC)
    return linked_repositories


@pytest.fixture
def ask_as(
    app: FastAPI,
    client: AsyncClient,
    demo_users: dict[str, User],
    auth_header: AuthHeader,
    connect: Connect,
) -> AskAs:
    """Return a function that asks as a user, by first name, with these replies of the model."""

    async def ask(first_name: str, *replies: str | AsyncIterator[str], **fields: Any) -> Response:
        async with FakeOllama(*replies).connect() as ollama:
            app.dependency_overrides[get_answer_connections] = lambda: connect(ollama)
            return await client.post(
                "/api/ask",
                json={"question": QUESTION} | fields,
                headers=auth_header(demo_users[first_name]),
            )

    return ask


def read_events(response: Response) -> list[tuple[str, Any]]:
    """Read the name and the data of each event in a stream that has ended."""
    events = []
    for event in response.text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in event.splitlines())
        events.append((fields["event"], json.loads(fields["data"])))
    return events


def read_message_id(response: Response) -> int:
    message_id: int = read_events(response)[0][1]["message_id"]
    return message_id


async def test_statements_come_one_by_one_and_then_the_sources_they_name(
    ask_as: AskAs, demo_projects: dict[str, Project]
) -> None:
    also = say("The project has one member.", "E1")

    response = await ask_as("Rohan", PLAN, reply(ROHAN_IS_A_MEMBER, also))

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    [started, first, second, (last_event, sources)] = read_events(response)
    assert started[0] == STARTED_EVENT
    assert [first, second] == [
        (STATEMENT_EVENT, ROHAN_IS_A_MEMBER.model_dump()),
        (STATEMENT_EVENT, also.model_dump()),
    ]
    assert last_event == SOURCES_EVENT
    assert [source["number"] for source in sources] == ["E1", "E2"]
    assert sources[1]["text"].startswith("Rohan Das (member, team Platform)")
    assert sources[1]["url"] == f"/projects/{demo_projects['Deploy Pipeline'].id}"


async def test_question_is_stored_with_its_answer_and_the_sources(
    ask_as: AskAs, session: AsyncSession, demo_users: dict[str, User]
) -> None:
    response = await ask_as("Rohan", PLAN, ANSWER)
    # What the request has not committed is lost when it ends.
    await session.rollback()

    message = await session.get_one(ChatMessage, read_message_id(response))
    assert (message.question, message.complete_question) == (QUESTION, QUESTION)
    assert message.statements == [ROHAN_IS_A_MEMBER.model_dump()]
    citations = (await session.scalars(select(AnswerCitation))).all()
    [source] = read_events(response)[-1][1]
    assert [(each.message_id, each.number, each.text) for each in citations] == [
        (message.id, "E2", source["text"])
    ]


async def test_source_in_a_file_is_stored_even_if_the_file_holds_a_nul_character(
    ask_as: AskAs,
    session: AsyncSession,
    chunk_index: ChunkIndex,
    synced_repositories: dict[str, Repository],
) -> None:
    chunk = Chunk("steps.txt", None, ChunkKind.DOC, 3, 4, "steps.txt", "Build it.\0\nShip it.")
    github_id = synced_repositories["Deploy Pipeline"].github_id
    await chunk_index.replace_chunks(github_id, SYNCED_SHA, [chunk])

    response = await ask_as(
        "Rohan",
        plan("code_search", "Deploy Pipeline"),
        reply(say("It is built and then shipped.", "E1")),
    )

    citation = (await session.scalars(select(AnswerCitation))).one()
    assert citation.text.endswith("Build it.\nShip it.")
    assert citation.place == "steps.txt lines 3 to 4 of Deploy Pipeline"
    assert citation.url.startswith(
        f"https://github.com/technova/deploy-pipeline/blob/{SYNCED_SHA}/"
    )
    assert read_events(response)[-1][1][0]["place"] == citation.place


async def test_next_question_can_continue_the_same_chat(
    ask_as: AskAs, session: AsyncSession
) -> None:
    first = read_events(await ask_as("Rohan", PLAN, ANSWER))[0][1]
    chat_session_id = first["chat_session_id"]

    second = await ask_as(
        "Rohan",
        in_full("Is Deploy Pipeline done?"),
        PLAN,
        ANSWER,
        question="Is it done?",
        chat_session_id=chat_session_id,
    )
    in_a_new_chat = await ask_as("Rohan", PLAN, ANSWER)

    assert read_events(second)[0][1]["chat_session_id"] == chat_session_id
    message = await session.get_one(ChatMessage, read_message_id(second))
    assert (message.question, message.complete_question) == (
        "Is it done?",
        "Is Deploy Pipeline done?",
    )
    assert message.id != first["message_id"]
    assert read_events(in_a_new_chat)[0][1]["chat_session_id"] != chat_session_id


async def test_question_in_full_is_stored_even_if_it_holds_a_nul_character(
    ask_as: AskAs, session: AsyncSession
) -> None:
    first = read_events(await ask_as("Rohan", PLAN, ANSWER))[0][1]

    second = await ask_as(
        "Rohan",
        in_full("Is Deploy Pipeline done?\0"),
        PLAN,
        ANSWER,
        question="Is it done?",
        chat_session_id=first["chat_session_id"],
    )

    message = await session.get_one(ChatMessage, read_message_id(second))
    assert message.complete_question == "Is Deploy Pipeline done?"


async def test_chat_of_somebody_else_gets_the_same_reply_as_one_that_does_not_exist(
    ask_as: AskAs, session: AsyncSession
) -> None:
    chat_session_id = read_events(await ask_as("Rohan", PLAN, ANSWER))[0][1]["chat_session_id"]

    hidden = await ask_as("Kavya", chat_session_id=chat_session_id)
    missing = await ask_as("Kavya", chat_session_id=chat_session_id + 1000)

    assert (hidden.status_code, hidden.json()) == (404, {"detail": "Chat not found"})
    assert (missing.status_code, missing.json()) == (404, {"detail": "Chat not found"})
    assert len((await session.scalars(select(ChatMessage))).all()) == 1


async def test_audit_log_holds_the_scope_and_all_evidence_that_the_model_got(
    ask_as: AskAs,
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    demo_projects: dict[str, Project],
) -> None:
    unknown = reply(say("It is not known who works on it.", "none"))

    # The facts hold no answer, so a wider search brings the evidence a second time.
    await ask_as("Kavya", plan("status", "Deploy Pipeline"), unknown, unknown)

    entry = (await session.scalars(select(AuditEntry))).one()
    assert (entry.user_id, entry.question) == (demo_users["Kavya"].id, QUESTION)
    assert entry.scope_team_ids == sorted([demo_teams["Platform"].id, demo_teams["Payments"].id])
    # No statement names the pages of the repository.
    repository_url = "https://github.com/technova/deploy-pipeline"
    assert entry.returned_item_ids == [
        f"/projects/{demo_projects['Deploy Pipeline'].id}",
        repository_url,
        f"{repository_url}/issues",
        f"{repository_url}/releases",
    ]


async def test_audit_log_joins_the_evidence_of_the_facts_and_of_the_wider_search(
    session: AsyncSession, demo_users: dict[str, User]
) -> None:
    entry = AuditEntry(
        user_id=demo_users["Rohan"].id, question=QUESTION, scope_team_ids=[], returned_item_ids=[]
    )
    session.add(entry)
    from_the_facts = ["/projects/1", "https://github.com/technova/shop/issues"]
    from_the_search = ["/projects/1", "https://github.com/technova/shop/blob/4f2a9c1/README.md"]

    for urls in (from_the_facts, from_the_search):
        evidence = {f"E{n}": EvidenceItem("A fact.", url) for n, url in enumerate(urls, 1)}
        await log_evidence(session, entry, evidence)

    assert entry.returned_item_ids == [*from_the_facts, from_the_search[1]]


async def test_question_about_a_hidden_project_is_logged_without_any_evidence(
    ask_as: AskAs, session: AsyncSession
) -> None:
    response = await ask_as("Rohan", plan("people", "Payment Gateway"))

    assert read_events(response)[1:] == [
        (STATEMENT_EVENT, {"sentence": NOT_IN_SCOPE, "sources": []}),
        (SOURCES_EVENT, []),
    ]
    assert (await session.scalars(select(AuditEntry))).one().returned_item_ids == []


async def test_evidence_is_in_the_audit_log_before_the_model_reads_it(
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    connect: Connect,
) -> None:
    model = FakeOllama(PLAN, ANSWER)
    logged_when_asked: list[list[str]] = []

    async def look_into_the_log_and_reply(request: httpx.Request) -> httpx.Response:
        async with session_factory() as other_session:
            query = select(AuditEntry.returned_item_ids)
            logged_when_asked.append((await other_session.scalars(query)).one())
        return model.answer(request)

    scope = await resolve_access_scope(session, demo_users["Rohan"])
    stored = await store_question(AskRequest(question=QUESTION), session, scope)
    transport = httpx.MockTransport(look_into_the_log_and_reply)
    async with OllamaClient("http://ollama.test", "m", transport) as ollama:
        async for _ in answer_question(stored, session, scope, connect(ollama)):
            pass

    # First the model makes the plan, then it gets the evidence.
    assert logged_when_asked == [[], [f"/projects/{demo_projects['Deploy Pipeline'].id}"]]


async def test_answer_is_not_stored_if_the_person_leaves_but_its_evidence_stays_in_the_log(
    session: AsyncSession, demo_users: dict[str, User], connect: Connect
) -> None:
    scope = await resolve_access_scope(session, demo_users["Rohan"])
    stored = await store_question(AskRequest(question=QUESTION), session, scope)
    async with (
        FakeOllama(PLAN, ANSWER).connect() as ollama,
        aclosing(answer_question(stored, session, scope, connect(ollama))) as stream,
    ):
        events = [(await anext(stream)).event, (await anext(stream)).event]
    await session.rollback()

    assert events == [STARTED_EVENT, STATEMENT_EVENT]
    assert len((await session.scalars(select(AuditEntry))).one().returned_item_ids) == 1
    message = (await session.scalars(select(ChatMessage))).one()
    assert (message.statements, message.trace) == (None, None)


async def test_answer_is_not_stored_if_the_model_breaks_off(
    ask_as: AskAs, session: AsyncSession
) -> None:
    whole_reply = reply(ROHAN_IS_A_MEMBER, say("He has made 5 commits.", "E2"))

    async def write_one_statement_and_break_off() -> AsyncIterator[str]:
        yield whole_reply[: whole_reply.index("He has")]
        raise httpx.ReadError("The connection was lost.")

    response = await ask_as("Rohan", PLAN, write_one_statement_and_break_off())

    assert read_events(response)[1:] == [
        (STATEMENT_EVENT, ROHAN_IS_A_MEMBER.model_dump()),
        (FAILED_EVENT, {"detail": NOT_FINISHED}),
    ]
    message = (await session.scalars(select(ChatMessage))).one()
    assert (message.statements, message.trace) == (None, None)


@pytest.mark.parametrize("service", ["language model", "graph", "model service", "search index"])
async def test_question_is_logged_and_the_person_told_if_a_service_does_not_answer(
    app: FastAPI,
    client: AsyncClient,
    session: AsyncSession,
    demo_users: dict[str, User],
    auth_header: AuthHeader,
    connect: Connect,
    unreachable_graph: AsyncDriver,
    service: str,
) -> None:
    topic = "shared" if service == "graph" else "code_search"
    model = FakeOllama(plan(topic, "Deploy Pipeline"))
    async with (
        model.connect() as ollama,
        OllamaClient(CLOSED_URL, "qwen3:4b") as closed_ollama,
        ModelServiceClient(CLOSED_URL) as closed_model_service,
    ):
        connections = connect(ollama)
        search = connections.chunk_search
        without_model_service = ChunkSearch(search.qdrant, closed_model_service, search.collection)
        without_index = ChunkSearch(
            AsyncQdrantClient(url=CLOSED_URL, check_compatibility=False),
            search.model_service,
            search.collection,
        )
        app.dependency_overrides[get_answer_connections] = lambda: {
            "language model": replace(connections, ollama=closed_ollama),
            "graph": replace(connections, graph=unreachable_graph),
            "model service": replace(connections, chunk_search=without_model_service),
            "search index": replace(connections, chunk_search=without_index),
        }[service]
        headers = auth_header(demo_users["Rohan"])
        response = await client.post("/api/ask", json={"question": QUESTION}, headers=headers)
    trace = await client.get(f"/api/ask/{read_message_id(response)}/trace", headers=headers)
    await session.rollback()

    assert read_events(response)[1:] == [(FAILED_EVENT, {"detail": NOT_FINISHED})]
    assert trace.status_code == 404
    assert (await session.scalars(select(AuditEntry))).one().question == QUESTION
    message = (await session.scalars(select(ChatMessage))).one()
    assert (message.statements, message.trace) == (None, None)


async def test_person_can_read_what_each_step_of_their_answer_did(
    ask_as: AskAs, client: AsyncClient, demo_users: dict[str, User], auth_header: AuthHeader
) -> None:
    message_id = read_message_id(await ask_as("Rohan", PLAN, ANSWER))

    response = await client.get(
        f"/api/ask/{message_id}/trace", headers=auth_header(demo_users["Rohan"])
    )

    assert response.status_code == 200
    steps = {step["name"]: step for step in response.json()}
    assert [name for name in steps if name not in COLLECTING_STEPS] == [
        "planner",
        "evidence_pack",
        "reasoning",
    ]
    assert steps["planner"]["result"]["plan"]["topics"] == ["people"]
    assert steps["evidence_pack"]["result"]["evidence"]["E2"]["text"].startswith("Rohan Das")
    assert steps["reasoning"]["result"]["checks"] == [
        {
            "written": ROHAN_IS_A_MEMBER.model_dump(),
            "verdict": "confirmed",
            "shown": [ROHAN_IS_A_MEMBER.model_dump()],
        }
    ]
    assert all(step["started_ms"] >= 0 and step["duration_ms"] >= 0 for step in steps.values())


async def test_nobody_else_can_read_the_steps_of_an_answer(
    ask_as: AskAs, client: AsyncClient, demo_users: dict[str, User], auth_header: AuthHeader
) -> None:
    message_id = read_message_id(await ask_as("Rohan", PLAN, ANSWER))

    for first_name in ("Kavya", "Meera"):
        response = await client.get(
            f"/api/ask/{message_id}/trace", headers=auth_header(demo_users[first_name])
        )

        assert (response.status_code, response.json()) == (404, {"detail": "Answer not found"})


async def test_supervisor_with_two_teams_loses_old_answers_together_with_a_team(
    ask_as: AskAs,
    client: AsyncClient,
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    auth_header: AuthHeader,
) -> None:
    kavya = demo_users["Kavya"]
    url = f"/api/ask/{read_message_id(await ask_as('Kavya', PLAN, ANSWER))}/trace"
    with_both_teams = await client.get(url, headers=auth_header(kavya))
    successor = User(
        email="new.supervisor@technova.test",
        full_name="New Supervisor",
        role=Role.SUPERVISOR,
        department_id=kavya.department_id,
    )
    session.add(successor)
    await session.flush()
    demo_teams["Payments"].supervisor_id = successor.id
    await session.flush()

    with_one_team = await client.get(url, headers=auth_header(kavya))
    asked_now = read_message_id(await ask_as("Kavya", PLAN, ANSWER))
    demo_teams["Payments"].supervisor_id = kavya.id
    await session.flush()
    new_answer = await client.get(f"/api/ask/{asked_now}/trace", headers=auth_header(kavya))

    assert [with_both_teams.status_code, with_one_team.status_code] == [200, 404]
    # This one was asked with a single team, and Kavya supervises both again.
    assert new_answer.status_code == 200


@pytest.mark.parametrize("question", ["", "   ", "x" * (TEXT_MAX_LENGTH + 1), "Who\0?"])
async def test_question_without_text_or_too_long_is_refused(ask_as: AskAs, question: str) -> None:
    assert (await ask_as("Rohan", question=question)).status_code == 422


async def test_only_a_signed_in_person_can_ask_read_steps_and_rate(client: AsyncClient) -> None:
    asked = await client.post("/api/ask", json={"question": QUESTION})
    read = await client.get("/api/ask/1/trace")
    rated = await client.post("/api/ask/1/feedback", json={"rating": "helpful"})

    assert [asked.status_code, read.status_code, rated.status_code] == [401, 401, 401]
