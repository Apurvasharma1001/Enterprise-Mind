"""The whole workflow with PostgreSQL, Neo4j and Qdrant, and prepared replies of the model."""

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime

import httpx
import pytest
from neo4j import AsyncDriver
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.fixed_replies import (
    NO_ANSWER,
    NOT_IN_SCOPE,
    REST_IS_MISSING,
    WHAT_CAN_BE_ASKED,
)
from app.agents.state import Statement
from app.agents.workflow import COLLECTING_STEPS, Connections, answer_workflow
from app.analysis.chunker import Chunk, ChunkKind
from app.analysis.file_inventory import InventoryFile
from app.auth.access_scope import resolve_access_scope
from app.db.models import Repository, User
from app.knowledge.postgres_writer import replace_files
from app.knowledge.vector_writer import ChunkIndex
from app.llm.ollama_client import OllamaClient
from app.retrieval.evidence_pack import EvidenceItem
from app.retrieval.vector_search import ChunkSearch
from tests.fake_ollama import FakeOllama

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
class Answer:
    """What the workflow sent while it answered a question."""

    # What the model was asked: first for a plan, then for statements.
    asked: list[str]
    statements: list[Statement] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)
    evidence: dict[str, EvidenceItem] = field(default_factory=dict)


type AskAs = Callable[..., Awaitable[Answer]]


def plan(topic: str, project: str | None = None, language: str | None = None) -> str:
    fields = {"folder": None, "language": language, "project": project, "search": None}
    return json.dumps(fields | {"topics": [topic]})


def reply(*statements: Statement) -> str:
    return json.dumps([statement.model_dump() for statement in statements])


def say(sentence: str, *sources: str) -> Statement:
    return Statement(sentence=sentence, sources=list(sources))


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
def connect(
    session_factory: async_sessionmaker[AsyncSession], graph: AsyncDriver, chunk_index: ChunkIndex
) -> Callable[[OllamaClient], Connections]:
    one_at_a_time = asyncio.Lock()

    @asynccontextmanager
    async def create_session() -> AsyncIterator[AsyncSession]:
        # The sessions of a test share one connection, which does one thing at a time.
        async with one_at_a_time, session_factory() as session:
            yield session

    search = ChunkSearch(chunk_index.qdrant, chunk_index.model_service, chunk_index.collection)
    return lambda ollama: Connections(create_session, graph, search, ollama)


@pytest.fixture
def ask_as(
    session: AsyncSession,
    demo_users: dict[str, User],
    connect: Callable[[OllamaClient], Connections],
) -> AskAs:
    """Return a function that asks as a user, by first name, with these replies of the model."""

    async def ask(first_name: str, *replies: str) -> Answer:
        scope = await resolve_access_scope(session, demo_users[first_name])
        model = FakeOllama(*replies)
        answer = Answer(model.asked)
        async with model.connect() as ollama:
            async for part in answer_workflow.astream(
                {"question": QUESTION, "scope": scope},
                context=connect(ollama),
                stream_mode=["custom", "updates"],
                version="v2",
            ):
                if part["type"] == "custom":
                    answer.statements.append(part["data"])
                elif part["type"] == "updates":
                    answer.steps.extend(part["data"])
                    if "evidence_pack" in part["data"]:
                        answer.evidence = part["data"]["evidence_pack"]["evidence"]
        assert model.replies == []
        return answer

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

    async def write_in_two_pieces() -> AsyncIterator[bytes]:
        for piece in (whole_reply[:middle], whole_reply[middle:]):
            yield json.dumps({"message": {"content": piece}}).encode() + b"\n"
            await first_statement_arrived.wait()

    def answer(request: httpx.Request) -> httpx.Response:
        if json.loads(request.content)["messages"][-1]["content"] == QUESTION:
            content = plan("people", "Deploy Pipeline")
            return httpx.Response(200, json={"message": {"content": content}})
        return httpx.Response(200, content=write_in_two_pieces())

    scope = await resolve_access_scope(session, demo_users["Rohan"])
    arrived = []
    transport = httpx.MockTransport(answer)
    async with OllamaClient("http://ollama.test", "m", transport) as ollama, asyncio.timeout(5):
        async for statement in answer_workflow.astream(
            {"question": QUESTION, "scope": scope}, context=connect(ollama), stream_mode="custom"
        ):
            arrived.append(statement)
            first_statement_arrived.set()

    assert len(arrived) == 2
