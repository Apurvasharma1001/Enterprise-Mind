"""The three agents that collect evidence, with PostgreSQL, Neo4j and Qdrant."""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import pytest
from neo4j import AsyncDriver
from neo4j.exceptions import ServiceUnavailable
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.knowledge_graph import collect_shared_items
from app.agents.planner import Plan, Topic
from app.agents.research import collect_passages
from app.agents.structured_data import collect_facts
from app.analysis.chunker import Chunk, ChunkKind
from app.analysis.dataset_detector import DetectedDataset
from app.analysis.dataset_rules import DatasetKind, DetectionRule
from app.analysis.file_inventory import InventoryFile
from app.analysis.known_technologies import TechnologyCategory
from app.analysis.technologies import DetectedTechnology, TechnologySource
from app.auth.access_scope import AccessScope, resolve_access_scope
from app.db.models import Project, Repository, User
from app.knowledge.graph_writer import rebuild_graph
from app.knowledge.postgres_writer import replace_datasets, replace_files, replace_technologies
from app.knowledge.vector_writer import ChunkIndex
from app.retrieval.evidence_pack import EvidenceItem
from app.retrieval.project_names import FoundProject, list_named_projects
from app.retrieval.vector_search import ChunkSearch
from tests.fake_model_service import FakeModelService

pytestmark = pytest.mark.anyio

type CollectAs = Callable[[str, Plan, list[str]], Awaitable[list[EvidenceItem]]]

SYNCED_SHA = "4f2a9c1"
SYNCED_AT = datetime(2026, 12, 23, 9, tzinfo=UTC)
QUESTION = "How does somebody log in?"
FASTAPI = DetectedTechnology(
    "FastAPI", TechnologyCategory.FRAMEWORK, ">=0.115", TechnologySource.MANIFEST, "pyproject.toml"
)
SALES = DetectedDataset(
    "sales.csv", DatasetKind.LOCAL_FILE, "src/report.py", 12, DetectionRule.PANDAS_READER
)
LOGIN = Chunk(
    path="app/login.py",
    language="Python",
    kind=ChunkKind.CODE,
    start_line=8,
    end_line=9,
    header="technova/shop app/login.py\nlog_in",
    text="def log_in(email, password):\n    return create_token(email)",
)
LOOKED_UP = [topic for topic in Topic if topic is not Topic.OTHER]


def plan_for(
    topic: Topic,
    project: str | None = "the project",
    language: str | None = None,
    folder: str | None = None,
) -> Plan:
    search = QUESTION if topic is Topic.CODE_SEARCH else None
    return Plan(topics=[topic], project=project, language=language, folder=folder, search=search)


@pytest.fixture
async def synced_projects(
    session: AsyncSession,
    graph: AsyncDriver,
    chunk_index: ChunkIndex,
    demo_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> dict[str, Project]:
    """The demo projects of three teams after a sync that found the same in each repository."""
    files = [InventoryFile("src/report.py", "Python", 120, None, None)]
    files.append(InventoryFile("docs/usage.md", "Markdown", 80, None, None))
    for repository in linked_repositories.values():
        repository.last_synced_sha = SYNCED_SHA
        repository.last_synced_at = SYNCED_AT
        await replace_files(session, repository.id, files)
        await replace_technologies(session, repository.id, [FASTAPI])
        await replace_datasets(session, repository.id, [SALES])
        await chunk_index.replace_chunks(repository.github_id, SYNCED_SHA, [LOGIN])
    await rebuild_graph(graph, session)
    return demo_projects


@pytest.fixture
def chunk_search(chunk_index: ChunkIndex) -> ChunkSearch:
    return ChunkSearch(chunk_index.qdrant, chunk_index.model_service, chunk_index.collection)


@pytest.fixture
def collect_as(
    session: AsyncSession,
    graph: AsyncDriver,
    chunk_search: ChunkSearch,
    demo_users: dict[str, User],
) -> CollectAs:
    """Return a function that lets all three agents collect evidence for a user, by first name.

    It hands them the projects by name whether the user may see them or not, to show that each
    agent applies the scope itself.
    """

    async def collect(first_name: str, plan: Plan, names: list[str]) -> list[EvidenceItem]:
        everything = await resolve_access_scope(session, demo_users["Meera"])
        projects = [
            project
            for project in await list_named_projects(session, everything)
            if project.project_name in names
        ]
        scope = await resolve_access_scope(session, demo_users[first_name])
        facts = await collect_facts(session, scope, plan, projects, QUESTION)
        shared = await collect_shared_items(graph, session, scope, plan, projects, QUESTION)
        passages = await collect_passages(session, scope, chunk_search, plan, projects)
        return [item for group in [*facts, *shared, passages] for item in group]

    return collect


def find_named(items: list[EvidenceItem], projects: dict[str, Project]) -> set[str]:
    """The demo projects that the items name, link to, or name or link a repository of."""
    shown = " ".join(f"{item.text} {item.url}" for item in items)
    return {
        name
        for name, project in projects.items()
        if name in shown
        or name.lower().replace(" ", "-") in shown
        or f"/projects/{project.id}" in shown.split()
    }


async def test_supervisor_with_two_teams_gets_evidence_of_both_teams_projects_and_nothing_else(
    collect_as: CollectAs, synced_projects: dict[str, Project]
) -> None:
    named = {}
    for topic in LOOKED_UP:
        items = await collect_as("Kavya", plan_for(topic), list(synced_projects))
        named[topic] = find_named(items, synced_projects)

    assert named == {topic: {"Deploy Pipeline", "Payment Gateway"} for topic in LOOKED_UP}


async def test_project_of_another_team_gives_no_evidence(
    collect_as: CollectAs, synced_projects: dict[str, Project]
) -> None:
    for topic in LOOKED_UP:
        assert await collect_as("Rohan", plan_for(topic), ["Payment Gateway"]) == []
        assert await collect_as("Vikram", plan_for(topic), ["Payment Gateway"]) != []


async def test_search_stays_within_the_project_that_the_question_names(
    collect_as: CollectAs, synced_projects: dict[str, Project]
) -> None:
    items = await collect_as("Meera", plan_for(Topic.CODE_SEARCH), ["Payment Gateway"])

    assert items == [
        EvidenceItem(
            "From app/login.py lines 8 to 9 of Payment Gateway:\n"
            "def log_in(email, password):\n    return create_token(email)",
            "https://github.com/technova/payment-gateway/blob/4f2a9c1/app/login.py?plain=1#L8-L9",
            "app/login.py lines 8 to 9 of Payment Gateway",
        )
    ]


async def test_search_without_a_project_covers_everything_in_scope_and_nothing_else(
    collect_as: CollectAs, synced_projects: dict[str, Project]
) -> None:
    items = await collect_as("Kavya", plan_for(Topic.CODE_SEARCH, project=None), [])

    assert find_named(items, synced_projects) == {"Deploy Pipeline", "Payment Gateway"}


async def test_project_that_was_named_and_not_found_gets_no_passages_of_another_one(
    collect_as: CollectAs, synced_projects: dict[str, Project], model_service: FakeModelService
) -> None:
    assert await collect_as("Kavya", plan_for(Topic.CODE_SEARCH, "Sales Dashboard"), []) == []
    assert model_service.embedded_questions == []


async def test_files_are_those_in_the_language_and_the_folder_of_the_plan(
    collect_as: CollectAs, synced_projects: dict[str, Project]
) -> None:
    async def list_paths(language: str | None, folder: str | None) -> list[str]:
        plan = plan_for(Topic.FILE_LIST, language=language, folder=folder)
        _, *entries = await collect_as("Rohan", plan, ["Deploy Pipeline"])
        return [item.text.rpartition(" ")[2] for item in entries]

    assert await list_paths("Python", None) == ["src/report.py."]
    assert await list_paths(None, "docs") == ["docs/usage.md."]
    assert await list_paths("Python", "docs") == []


async def test_repository_that_is_not_synced_yet_is_named_whatever_the_question_is_about(
    session: AsyncSession,
    collect_as: CollectAs,
    synced_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> None:
    linked_repositories["Deploy Pipeline"].last_synced_at = None
    await session.flush()

    for topic in Topic:
        first, *_ = await collect_as("Rohan", plan_for(topic), ["Deploy Pipeline"])
        assert first.text.startswith(
            "technova/deploy-pipeline of Deploy Pipeline is not synced yet"
        )


async def test_shared_items_say_who_else_uses_them_and_when_only_a_file_name_is_equal(
    collect_as: CollectAs, synced_projects: dict[str, Project]
) -> None:
    items = await collect_as("Kavya", plan_for(Topic.SHARED), ["Deploy Pipeline"])

    project_page = f"/projects/{synced_projects['Deploy Pipeline'].id}"
    other_repository = "https://github.com/technova/payment-gateway/blob/4f2a9c1"
    assert items == [
        EvidenceItem(
            "Deploy Pipeline has 1 dataset (sales.csv) and 1 technology (FastAPI) in common with"
            " other projects in your access scope, going by their names.",
            project_page,
        ),
        EvidenceItem(
            "The dataset sales.csv, which Deploy Pipeline uses, is also used by Payment Gateway of"
            " the team Payments. Only the name of the file is known to be the same.",
            f"{other_repository}/src/report.py?plain=1#L12",
        ),
        EvidenceItem(
            "The framework FastAPI, which Deploy Pipeline uses, is also used by Payment Gateway of"
            " the team Payments.",
            f"{other_repository}/pyproject.toml",
        ),
    ]


async def test_project_that_shares_nothing_in_scope_says_only_that(
    collect_as: CollectAs, synced_projects: dict[str, Project]
) -> None:
    [item] = await collect_as("Rohan", plan_for(Topic.SHARED), ["Deploy Pipeline"])

    assert item.text == (
        "No other project in your access scope uses a dataset or a technology of Deploy Pipeline."
    )


async def test_graph_is_asked_only_when_the_question_is_about_what_projects_share(
    session: AsyncSession,
    unreachable_graph: AsyncDriver,
    demo_users: dict[str, User],
    synced_projects: dict[str, Project],
) -> None:
    scope: AccessScope = await resolve_access_scope(session, demo_users["Rohan"])
    projects: list[FoundProject] = await list_named_projects(session, scope)

    async def collect(topic: Topic) -> list[list[EvidenceItem]]:
        plan = plan_for(topic)
        return await collect_shared_items(
            unreachable_graph, session, scope, plan, projects, QUESTION
        )

    assert await collect(Topic.TECHNOLOGIES) == []
    with pytest.raises(ServiceUnavailable):
        await collect(Topic.SHARED)
