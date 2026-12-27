"""The whole workflow with PostgreSQL, Neo4j and Qdrant, and prepared replies of the model."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import anyio
import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.answer import Answer
from app.agents.fixed_replies import (
    NO_ANSWER,
    NOT_IN_SCOPE,
    REST_IS_MISSING,
    WHAT_CAN_BE_ASKED,
)
from app.agents.state import Statement, Verdict
from app.agents.workflow import COLLECTING_STEPS, Connections
from app.analysis.chunker import Chunk, ChunkKind
from app.analysis.file_inventory import InventoryFile
from app.auth.access_scope import resolve_access_scope
from app.db.models import Repository, User
from app.db.repositories.chats import EarlierQuestion
from app.knowledge.postgres_writer import replace_files
from app.knowledge.vector_writer import ChunkIndex
from app.llm.ollama_client import OllamaClient
from app.retrieval.evidence_pack import EvidenceItem
from tests.fake_ollama import FakeOllama, in_full, plan, reply, say

pytestmark = pytest.mark.anyio

SYNCED_SHA = "4f2a9c1"
QUESTION = "What about it?"
LOGIN = Chunk(
    path="app/login.py",
    language="Python",
    kind=ChunkKind.CODE,
    start_line=8,
    end_line=9,
    header="app/login.py\nlog_in",
    text="def log_in(email, password):\n    return create_token(email)",
)
LOGIN_PLACE = "app/login.py lines 8 to 9 of Deploy Pipeline"
ROHAN_IS_A_MEMBER = Statement(sentence="Rohan Das is a declared member.", sources=["E2"])


@dataclass
class FinishedAnswer:
    # What the model was asked: first for a plan, then for statements.
    asked: list[str]
    statements: list[Statement]
    steps: list[str]
    evidence: dict[str, EvidenceItem]


type AskAs = Callable[..., Awaitable[FinishedAnswer]]


@pytest.fixture(autouse=True)
async def synced_repositories(
    session: AsyncSession, chunk_index: ChunkIndex, linked_repositories: dict[str, Repository]
) -> None:
    """Three teams have a project with one repository each, and the same file in all of them."""
    file = InventoryFile("app/login.py", "Python", 120, None, None)
    for repository in linked_repositories.values():
        repository.last_synced_sha = SYNCED_SHA
        repository.last_synced_at = datetime(2026, 12, 23, 9, tzinfo=UTC)
        await replace_files(session, repository.id, [file])
        await chunk_index.replace_chunks(repository.github_id, SYNCED_SHA, [LOGIN])
    await session.flush()


@pytest.fixture
def ask_as(
    session: AsyncSession,
    demo_users: dict[str, User],
    connect: Callable[[OllamaClient], Connections],
) -> AskAs:
    """Return a function that asks as a user, by first name, with these replies of the model."""

    async def ask(first_name: str, *replies: str) -> FinishedAnswer:
        scope = await resolve_access_scope(session, demo_users[first_name])
        model = FakeOllama(*replies)
        answer = Answer(QUESTION)
        async with model.connect() as ollama:
            sent = [part async for part in answer.write(connect(ollama), scope)]
        assert model.replies == []
        assert [part for part in sent if isinstance(part, Statement)] == answer.statements
        steps = [step.name for step in answer.trace]
        return FinishedAnswer(model.asked, answer.statements, steps, answer.evidence)

    return ask


async def test_statements_cite_the_evidence_that_the_agents_collected(ask_as: AskAs) -> None:
    answer = await ask_as("Rohan", plan("people", "Deploy Pipeline"), reply(ROHAN_IS_A_MEMBER))

    assert answer.statements == [ROHAN_IS_A_MEMBER]
    assert answer.evidence["E2"].text.startswith("Rohan Das (member, team Platform)")
    assert all(
        f"[{number}] {item.text}" in answer.asked[1] for number, item in answer.evidence.items()
    )
    assert answer.steps[0] == "planner"
    assert set(answer.steps[1:4]) == set(COLLECTING_STEPS)
    assert answer.steps[4:] == ["evidence_pack", "reasoning"]


async def test_follow_up_is_written_in_full_before_anything_else(
    session: AsyncSession,
    demo_users: dict[str, User],
    connect: Callable[[OllamaClient], Connections],
) -> None:
    scope = await resolve_access_scope(session, demo_users["Rohan"])
    complete = "Who works on Deploy Pipeline?"
    model = FakeOllama(
        in_full(complete), plan("people", "Deploy Pipeline"), reply(ROHAN_IS_A_MEMBER)
    )
    answer = Answer("And who works on it?", [EarlierQuestion("How far is it?", "It is done.")])
    async with model.connect() as ollama:
        async for _ in answer.write(connect(ollama), scope):
            pass

    assert answer.question == complete
    assert (answer.trace[0].name, answer.trace[0].result) == ("memory", {"question": complete})
    # The Planner and the Reasoning Agent get nothing else of the chat.
    assert model.asked[1] == complete
    assert model.asked[2].endswith(f"\nQuestion: {complete}\n")
    assert "How far is it?" not in model.asked[2]
    assert answer.statements == [ROHAN_IS_A_MEMBER]


async def test_hidden_project_gets_the_same_reply_as_one_that_does_not_exist(
    ask_as: AskAs,
) -> None:
    for name in ("Payment Gateway", "Project Falcon"):
        # No second reply is prepared, because the model is not asked to answer.
        answer = await ask_as("Rohan", plan("people", name))

        assert answer.statements == [say(NOT_IN_SCOPE)]
        assert answer.steps == ["planner", "fixed_reply"]


async def test_claim_about_a_hidden_project_of_the_question_is_not_shown(ask_as: AskAs) -> None:
    claim = say("Deploy Pipeline and Payment Gateway belong to the team Platform.", "E1")

    answer = await ask_as("Rohan", plan("people", "Deploy Pipeline"), reply(claim))

    assert answer.statements == [say(answer.evidence["E1"].text, "E1")]
    assert "Payment Gateway" not in answer.statements[0].sentence


async def test_supervisor_with_two_teams_can_ask_about_both_and_nothing_else(
    ask_as: AskAs,
) -> None:
    advice = await ask_as("Kavya", plan("other"))
    search = await ask_as("Kavya", plan("code_search"), reply(say("It logs in.", "E1")))

    assert advice.statements == [
        say(
            f"{WHAT_CAN_BE_ASKED} The projects in your access scope: Deploy Pipeline and Payment"
            " Gateway."
        )
    ]
    assert {item.place for item in search.evidence.values()} == {
        LOGIN_PLACE,
        "app/login.py lines 8 to 9 of Payment Gateway",
    }
    assert "sales" not in search.asked[1].lower()


async def test_files_are_listed_from_the_facts_without_the_model(ask_as: AskAs) -> None:
    answer = await ask_as("Rohan", plan("file_list", "Deploy Pipeline", "Python"))

    assert answer.statements == [
        say("Deploy Pipeline has 1 Python file.", "E1"),
        say(
            "The Python files of Deploy Pipeline in technova/deploy-pipeline include app/login.py.",
            "E2",
        ),
    ]


async def test_search_within_the_project_follows_when_the_facts_hold_no_answer(
    ask_as: AskAs,
) -> None:
    unknown = say("It is not known how somebody logs in.", "none")
    found = say("The function log_in returns create_token(email).", "E3")

    answer = await ask_as("Kavya", plan("people", "Deploy Pipeline"), reply(unknown), reply(found))

    assert answer.statements == [found]
    # The facts are still there, and the search did not leave the project.
    assert [item.place for item in answer.evidence.values()] == [None, None, LOGIN_PLACE]
    assert answer.steps[4:] == [
        "evidence_pack",
        "reasoning",
        "wider_search",
        "evidence_pack",
        "reasoning",
    ]


@pytest.mark.parametrize(
    ("topic", "closest"),
    [
        ("code_search", f"See {LOGIN_PLACE}."),
        (
            "shared",
            "No other project in your access scope uses a dataset or a technology of Deploy"
            " Pipeline.",
        ),
    ],
)
async def test_question_without_an_answer_gets_what_comes_closest(
    ask_as: AskAs, topic: str, closest: str
) -> None:
    unknown = say("It is not known who pays for it.", "none")

    answer = await ask_as("Rohan", plan(topic, "Deploy Pipeline"), reply(unknown))

    assert answer.steps[4:] == ["evidence_pack", "reasoning", "no_answer"]
    assert answer.statements == [
        say(f"{NO_ANSWER} This comes closest:"),
        say(closest, "E1"),
    ]


async def test_answer_says_when_a_part_of_the_question_stays_open(ask_as: AskAs) -> None:
    unknown = say("It is not known who pays for it.", "none")

    answer = await ask_as(
        "Rohan", plan("people", "Deploy Pipeline"), reply(unknown, ROHAN_IS_A_MEMBER)
    )

    assert answer.statements == [ROHAN_IS_A_MEMBER, say(REST_IS_MISSING)]


async def test_fact_that_takes_the_place_of_two_wrong_statements_is_shown_once(
    ask_as: AskAs,
) -> None:
    wrong = [
        say("Rohan Das is a declared member with 5 commits.", "E2"),
        say("Rohan Das is a declared member with 7 commits.", "E2"),
    ]

    answer = await ask_as("Rohan", plan("people", "Deploy Pipeline"), reply(*wrong))

    assert answer.statements == [say(answer.evidence["E2"].text, "E2")]


async def test_statement_is_sent_while_the_model_writes_the_next_one(
    session: AsyncSession,
    demo_users: dict[str, User],
    connect: Callable[[OllamaClient], Connections],
) -> None:
    first_statement_arrived = asyncio.Event()
    whole_reply = reply(ROHAN_IS_A_MEMBER, say("He is a member.", "E2"))
    middle = whole_reply.index("He is")

    async def write_in_two_pieces() -> AsyncIterator[str]:
        yield whole_reply[:middle]
        await first_statement_arrived.wait()
        yield whole_reply[middle:]

    scope = await resolve_access_scope(session, demo_users["Rohan"])
    arrived = []
    model = FakeOllama(plan("people", "Deploy Pipeline"), write_in_two_pieces())
    async with model.connect() as ollama, asyncio.timeout(5):
        async for part in Answer(QUESTION).write(connect(ollama), scope):
            if isinstance(part, Statement):
                arrived.append(part)
                first_statement_arrived.set()

    assert len(arrived) == 2


async def test_trace_holds_when_each_step_ran_and_what_it_found(
    session: AsyncSession,
    demo_users: dict[str, User],
    connect: Callable[[OllamaClient], Connections],
) -> None:
    replies = [plan("people", "Deploy Pipeline"), reply(say("Rohan has 5 commits.", "E2"))]

    async def answer_after_a_while(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.05)
        return httpx.Response(200, json={"message": {"content": replies.pop(0)}})

    scope = await resolve_access_scope(session, demo_users["Rohan"])
    answer = Answer(QUESTION)
    transport = httpx.MockTransport(answer_after_a_while)
    async with OllamaClient("http://ollama.test", "m", transport) as ollama:
        async for _ in answer.write(connect(ollama), scope):
            pass

    steps = {step.name: step for step in answer.trace}
    assert steps["planner"].result["projects"][0].project_name == "Deploy Pipeline"
    assert steps["planner"].duration_ms >= 50
    # The three agents that collect evidence work side by side, once the plan is there.
    collecting = [steps[name] for name in COLLECTING_STEPS]
    last_start = max(step.started_ms for step in collecting)
    assert last_start <= min(step.started_ms + step.duration_ms for step in collecting)
    assert steps["research"].started_ms >= steps["planner"].duration_ms
    assert steps["evidence_pack"].result == {"evidence": answer.evidence}
    [check] = steps["reasoning"].result["checks"]
    assert (check.written.sentence, check.verdict) == ("Rohan has 5 commits.", Verdict.REPLACED)
    assert check.shown == answer.statements


async def test_model_stops_when_the_reader_leaves(
    session: AsyncSession,
    demo_users: dict[str, User],
    connect: Callable[[OllamaClient], Connections],
) -> None:
    is_writing, has_stopped = asyncio.Event(), asyncio.Event()

    async def write_without_an_end() -> AsyncIterator[str]:
        try:
            yield "["
            is_writing.set()
            await asyncio.sleep(60)
        finally:
            has_stopped.set()

    scope = await resolve_access_scope(session, demo_users["Rohan"])
    model = FakeOllama(plan("people", "Deploy Pipeline"), write_without_an_end())
    async with model.connect() as ollama:

        async def read() -> None:
            async for _ in Answer(QUESTION).write(connect(ollama), scope):
                pass

        # The web server ends the request of a reader who has left in the same way.
        async with anyio.create_task_group() as request:
            request.start_soon(read)
            await is_writing.wait()
            request.cancel_scope.cancel()
        async with asyncio.timeout(5):
            await has_stopped.wait()
