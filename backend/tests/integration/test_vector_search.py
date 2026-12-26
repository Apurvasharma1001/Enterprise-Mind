from collections.abc import Awaitable, Callable
from dataclasses import replace

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.chunker import Chunk, ChunkKind
from app.auth.access_scope import resolve_access_scope
from app.db.models import Project, ProjectRepository, Repository, User
from app.knowledge.vector_writer import ChunkIndex
from app.retrieval.vector_search import ChunkSearch, FoundChunk
from tests.fake_model_service import FakeModelService

pytestmark = pytest.mark.anyio

type SearchAs = Callable[..., Awaitable[list[FoundChunk]]]

COMMIT = "1111111111111111111111111111111111111111"
QUESTION = "How does somebody log in?"
LOGIN = Chunk(
    path="app/login.py",
    language="Python",
    kind=ChunkKind.CODE,
    start_line=8,
    end_line=9,
    header="technova/shop app/login.py\nlog_in",
    text="def log_in(email, password):\n    return create_token(email)",
)


@pytest.fixture
def search_as(
    session: AsyncSession, demo_users: dict[str, User], chunk_index: ChunkIndex
) -> SearchAs:
    """Return a function that searches as the demo user with a first name, or in some projects."""
    chunk_search = ChunkSearch(
        chunk_index.qdrant, chunk_index.model_service, chunk_index.collection
    )

    async def search(first_name: str, question: str, *projects: Project) -> list[FoundChunk]:
        scope = await resolve_access_scope(session, demo_users[first_name])
        project_ids = [project.id for project in projects] if projects else None
        return await chunk_search.find_chunks(session, scope, question, 10, project_ids)

    return search


@pytest.fixture
async def indexed_repositories(
    chunk_index: ChunkIndex, linked_repositories: dict[str, Repository]
) -> dict[str, Repository]:
    """A repository of each of three teams, by project name, with the same file in the index."""
    for repository in linked_repositories.values():
        await chunk_index.replace_chunks(repository.github_id, COMMIT, [LOGIN])
    return linked_repositories


@pytest.fixture
def rohans_repository(linked_repositories: dict[str, Repository]) -> int:
    """GitHub's id of the only repository that Rohan sees."""
    return linked_repositories["Deploy Pipeline"].github_id


def list_names(found_chunks: list[FoundChunk]) -> list[str]:
    return sorted(found.repository_name for found in found_chunks)


def list_texts(found_chunks: list[FoundChunk]) -> list[str]:
    return [found.chunk.text for found in found_chunks]


def make_stock_chunks(count: int) -> list[Chunk]:
    # Each text is longer than the one before, so the search by words puts them in one order.
    texts = ["item" + " of stock" * number for number in range(count)]
    return [replace(LOGIN, header="", text=text) for text in texts]


async def test_member_finds_only_their_teams_repositories(
    search_as: SearchAs, indexed_repositories: dict[str, Repository]
) -> None:
    found = await search_as("Rohan", QUESTION)

    assert list_names(found) == ["technova/deploy-pipeline"]


async def test_supervisor_with_two_teams_finds_both_teams_repositories_and_nothing_else(
    search_as: SearchAs, indexed_repositories: dict[str, Repository]
) -> None:
    found = await search_as("Kavya", QUESTION)

    assert list_names(found) == ["technova/deploy-pipeline", "technova/payment-gateway"]


async def test_org_manager_finds_every_teams_repositories(
    search_as: SearchAs, indexed_repositories: dict[str, Repository]
) -> None:
    found = await search_as("Meera", QUESTION)

    assert list_names(found) == [
        "technova/deploy-pipeline",
        "technova/payment-gateway",
        "technova/sales-dashboard",
    ]


async def test_search_in_some_projects_finds_only_those_in_scope(
    search_as: SearchAs,
    demo_projects: dict[str, Project],
    indexed_repositories: dict[str, Repository],
) -> None:
    payment_gateway, sales = demo_projects["Payment Gateway"], demo_projects["Sales Dashboard"]

    assert list_names(await search_as("Meera", QUESTION, payment_gateway)) == [
        "technova/payment-gateway"
    ]
    assert list_names(await search_as("Kavya", QUESTION, payment_gateway, sales)) == [
        "technova/payment-gateway"
    ]
    assert await search_as("Kavya", QUESTION, sales) == []


async def test_team_without_repositories_finds_nothing_and_asks_no_model(
    search_as: SearchAs,
    indexed_repositories: dict[str, Repository],
    model_service: FakeModelService,
) -> None:
    assert await search_as("Ananya", QUESTION) == []
    assert model_service.embedded_questions == []
    assert model_service.scored_passages == []


async def test_unlinked_repository_is_no_longer_found_although_its_chunks_stay(
    session: AsyncSession,
    search_as: SearchAs,
    chunk_index: ChunkIndex,
    indexed_repositories: dict[str, Repository],
) -> None:
    repository = indexed_repositories["Deploy Pipeline"]
    await session.execute(
        delete(ProjectRepository).where(ProjectRepository.repository_id == repository.id)
    )

    assert await search_as("Rohan", QUESTION) == []
    assert await chunk_index.count_chunks(repository.github_id) == 1


async def test_repository_that_a_second_team_links_is_found_by_that_team_at_once(
    session: AsyncSession,
    search_as: SearchAs,
    demo_projects: dict[str, Project],
    indexed_repositories: dict[str, Repository],
) -> None:
    shared = indexed_repositories["Payment Gateway"]
    deploy_pipeline = demo_projects["Deploy Pipeline"]
    session.add(ProjectRepository(project_id=deploy_pipeline.id, repository_id=shared.id))
    await session.flush()

    found = await search_as("Rohan", QUESTION)

    assert list_names(found) == ["technova/deploy-pipeline", "technova/payment-gateway"]


async def test_better_matches_outside_the_scope_take_no_places(
    search_as: SearchAs,
    chunk_index: ChunkIndex,
    linked_repositories: dict[str, Repository],
    rohans_repository: int,
    model_service: FakeModelService,
) -> None:
    # Many more chunks than the two searches find and the reranker gets.
    other_team = linked_repositories["Payment Gateway"].github_id
    await chunk_index.replace_chunks(other_team, COMMIT, make_stock_chunks(300))
    await chunk_index.replace_chunks(rohans_repository, COMMIT, [LOGIN])

    found = await search_as("Rohan", "item of stock")

    assert list_texts(found) == [LOGIN.text]
    assert model_service.scored_passages == [LOGIN.passage]


@pytest.mark.parametrize(
    "indexed",
    [LOGIN, replace(LOGIN, path="login.ipynb", start_line=None, end_line=None)],
    ids=["code", "notebook without line numbers"],
)
async def test_found_chunk_names_its_repository_commit_and_lines(
    search_as: SearchAs, chunk_index: ChunkIndex, rohans_repository: int, indexed: Chunk
) -> None:
    await chunk_index.replace_chunks(rohans_repository, COMMIT, [indexed])

    found = await search_as("Rohan", QUESTION)

    assert found == [FoundChunk("technova/deploy-pipeline", COMMIT, indexed)]


async def test_chunk_is_found_by_its_words_alone(
    search_as: SearchAs, chunk_index: ChunkIndex, rohans_repository: int
) -> None:
    refund = replace(LOGIN, header="", text="pay a refund")
    await chunk_index.replace_chunks(rohans_repository, COMMIT, [*make_stock_chunks(100), refund])

    found = await search_as("Rohan", "refund")

    # One of the first two, because the made-up vector of the question puts any chunk first.
    assert refund.text in list_texts(found)[:2]


async def test_chunk_is_found_by_its_meaning_alone(
    search_as: SearchAs,
    chunk_index: ChunkIndex,
    rohans_repository: int,
    model_service: FakeModelService,
) -> None:
    # Qdrant leaves out words as common as these, so only the vectors can find the chunk. Made-up
    # vectors are equal for equal texts, and a chunk is embedded with its header and a line break.
    common_words = replace(LOGIN, header="", text="to be or not to be")
    chunks = [*make_stock_chunks(100), common_words]
    await chunk_index.replace_chunks(rohans_repository, COMMIT, chunks)

    found = await search_as("Rohan", "\nto be or not to be")

    assert list_texts(found)[0] == common_words.text
    assert model_service.embedded_questions == ["\nto be or not to be"]


async def test_reranker_moves_a_chunk_up_without_deciding_alone(
    search_as: SearchAs,
    chunk_index: ChunkIndex,
    rohans_repository: int,
    model_service: FakeModelService,
) -> None:
    await chunk_index.replace_chunks(rohans_repository, COMMIT, make_stock_chunks(100))
    before = await search_as("Rohan", "item of stock")
    tenth = before[9]

    model_service.favored_passage = tenth.chunk.passage
    after = await search_as("Rohan", "item of stock")

    # The tenth chunk of the search now has the best score. The fifth, whose two places add up to
    # the same sum, stays ahead because the search put it first.
    assert after == [*before[:5], tenth, *before[5:9]]


async def test_repository_that_is_not_indexed_yet_finds_nothing(
    search_as: SearchAs, rohans_repository: int, chunk_index: ChunkIndex
) -> None:
    assert await chunk_index.count_chunks(rohans_repository) == 0
    assert await search_as("Rohan", QUESTION) == []


async def test_same_question_finds_the_same_chunks_in_the_same_order(
    search_as: SearchAs, chunk_index: ChunkIndex, rohans_repository: int
) -> None:
    await chunk_index.replace_chunks(rohans_repository, COMMIT, make_stock_chunks(100))

    first_answer = await search_as("Rohan", "item of stock")
    later_answers = [await search_as("Rohan", "item of stock") for _ in range(4)]

    assert len(first_answer) == 10
    assert later_answers == [first_answer] * 4
