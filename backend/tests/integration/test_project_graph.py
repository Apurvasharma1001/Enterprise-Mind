import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime

import pytest
from neo4j import AsyncDriver
from neo4j.exceptions import ServiceUnavailable
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.contributors import Contributor
from app.analysis.dataset_detector import DetectedDataset
from app.analysis.dataset_rules import DatasetKind, DetectionRule
from app.analysis.known_technologies import TechnologyCategory
from app.analysis.technologies import DetectedTechnology, TechnologySource
from app.auth.access_scope import AccessScope, resolve_access_scope
from app.config import Settings
from app.db.models import Project, ProjectRepository, Repository, Team, User
from app.knowledge.contributor_links import link_contributors
from app.knowledge.graph_writer import create_graph_driver, rebuild_graph
from app.knowledge.postgres_writer import (
    replace_contributors,
    replace_datasets,
    replace_technologies,
)
from app.retrieval.evidence import Evidence
from app.retrieval.project_graph import (
    Connection,
    GraphNode,
    SharedItem,
    SharedUse,
    list_shared_items,
    read_project_graph,
)

pytestmark = pytest.mark.anyio

type ReadGraph = Callable[[AsyncDriver, AsyncSession, AccessScope, int], Awaitable[object]]

SYNCED_SHA = "4f2a9c1"
AUTUMN = datetime(2026, 10, 5, tzinfo=UTC)
PYTHON = DetectedTechnology(
    "Python", TechnologyCategory.LANGUAGE, None, TechnologySource.LANGUAGES_API, None
)
SQLALCHEMY = DetectedTechnology(
    "SQLAlchemy", TechnologyCategory.LIBRARY, ">=2.0", TechnologySource.MANIFEST, "pyproject.toml"
)
SALES = DetectedDataset(
    "sales.csv", DatasetKind.LOCAL_FILE, "src/report.py", 12, DetectionRule.PANDAS_READER
)
GRAPH_READS: dict[str, ReadGraph] = {
    "read_project_graph": read_project_graph,
    "list_shared_items": list_shared_items,
}
READS = pytest.mark.parametrize("read", GRAPH_READS.values(), ids=GRAPH_READS.keys())


@pytest.fixture
async def synced_projects(
    session: AsyncSession,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> dict[str, Project]:
    """The demo projects, whose repositories all hold Python, the same dataset and commits of Rohan.

    The two projects of Kavya's teams also share a library.
    """
    rohan = demo_users["Rohan"]
    commits = Contributor(rohan.full_name, rohan.email, None, 3, AUTUMN, AUTUMN, [])
    for project_name, repository in linked_repositories.items():
        repository.last_synced_sha = SYNCED_SHA
        technologies = [PYTHON] if project_name == "Sales Dashboard" else [PYTHON, SQLALCHEMY]
        await replace_technologies(session, repository.id, technologies)
        await replace_datasets(session, repository.id, [SALES])
        await replace_contributors(session, repository.id, [commits])
    await link_contributors(session)
    await rebuild_graph(graph, session)
    return demo_projects


async def read_triples(
    graph: AsyncDriver, session: AsyncSession, user: User, project: Project
) -> list[tuple[str, str, str]]:
    """Read a project's graph as a user, as the names around each kind of connection."""
    scope = await resolve_access_scope(session, user)
    connections = await read_project_graph(graph, session, scope, project.id)
    return [(found.source.name, found.kind, found.target.name) for found in connections]


async def read_shared_names(
    graph: AsyncDriver, session: AsyncSession, user: User, project: Project
) -> dict[str, list[str]]:
    """The projects that share something with a project, by what they share, as a user sees it."""
    scope = await resolve_access_scope(session, user)
    items = await list_shared_items(graph, session, scope, project.id)
    return {item.name: [use.project_name for use in item.uses] for item in items}


@READS
async def test_supervisor_with_two_teams_reads_both_teams_projects_and_nothing_else(
    session: AsyncSession,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    synced_projects: dict[str, Project],
    read: ReadGraph,
) -> None:
    kavya_scope = await resolve_access_scope(session, demo_users["Kavya"])

    readable = {
        name
        for name, project in synced_projects.items()
        if await read(graph, session, kavya_scope, project.id)
    }

    assert readable == {"Deploy Pipeline", "Payment Gateway"}


@READS
async def test_project_of_another_team_reads_like_one_that_does_not_exist(
    session: AsyncSession,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    synced_projects: dict[str, Project],
    read: ReadGraph,
) -> None:
    kavya_scope = await resolve_access_scope(session, demo_users["Kavya"])
    unused_id = max(project.id for project in synced_projects.values()) + 1

    # Kavya's two projects share everything that this project of another department uses, so an
    # answer that named them would tell what it uses.
    out_of_scope = await read(graph, session, kavya_scope, synced_projects["Sales Dashboard"].id)

    assert out_of_scope == []
    assert await read(graph, session, kavya_scope, unused_id) == []


@READS
async def test_read_fails_at_once_while_neo4j_is_off(
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    read: ReadGraph,
) -> None:
    kavya_scope = await resolve_access_scope(session, demo_users["Kavya"])
    project_id = demo_projects["Payment Gateway"].id

    # Nothing listens on this port. A query alone would try for 30 seconds.
    async with create_graph_driver(Settings(neo4j_uri="bolt://localhost:1")) as graph:
        with pytest.raises(ServiceUnavailable):
            async with asyncio.timeout(5):
                await read(graph, session, kavya_scope, project_id)


async def test_project_graph_connects_the_project_its_team_its_people_and_what_it_uses(
    session: AsyncSession,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    synced_projects: dict[str, Project],
) -> None:
    triples = await read_triples(
        graph, session, demo_users["Kavya"], synced_projects["Payment Gateway"]
    )

    # Priya is a member of the team, but has nothing to do with this project.
    assert triples == [
        ("Rohan Das", "CONTRIBUTED_TO", "technova/payment-gateway"),
        ("Payment Gateway", "HAS_REPOSITORY", "technova/payment-gateway"),
        ("Arjun Mehta", "HEADS", "Engineering"),
        ("Vikram Singh", "MEMBER_OF", "Payments"),
        ("Payments", "OWNS", "Payment Gateway"),
        ("Payments", "PART_OF", "Engineering"),
        ("Kavya Iyer", "SUPERVISES", "Payments"),
        ("technova/payment-gateway", "USES", "Python"),
        ("technova/payment-gateway", "USES", "SQLAlchemy"),
        ("technova/payment-gateway", "USES_DATASET", "sales.csv"),
        ("Vikram Singh", "WORKS_ON", "Payment Gateway"),
    ]


async def test_connection_names_the_kind_and_the_id_of_both_nodes(
    session: AsyncSession,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    synced_projects: dict[str, Project],
) -> None:
    vikram_scope = await resolve_access_scope(session, demo_users["Vikram"])
    project = synced_projects["Payment Gateway"]

    connections = await read_project_graph(graph, session, vikram_scope, project.id)

    team = GraphNode("Team", project.team_id, "Payments")
    owned = GraphNode("Project", project.id, "Payment Gateway")
    assert Connection(team, "OWNS", owned) in connections


async def test_author_whom_the_user_may_not_see_is_left_out(
    session: AsyncSession,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    synced_projects: dict[str, Project],
) -> None:
    # Rohan of the Platform team wrote commits in this repository of the Payments team.
    project = synced_projects["Payment Gateway"]
    commits = ("Rohan Das", "CONTRIBUTED_TO", "technova/payment-gateway")

    seen_by_kavya = await read_triples(graph, session, demo_users["Kavya"], project)
    seen_by_vikram = await read_triples(graph, session, demo_users["Vikram"], project)

    assert set(seen_by_kavya) - set(seen_by_vikram) == {commits}


async def test_technology_that_two_files_name_is_connected_once(
    session: AsyncSession,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    synced_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> None:
    repository = linked_repositories["Payment Gateway"]
    second_use = replace(SQLALCHEMY, version="==2.0.36", evidence_path="requirements.txt")
    await replace_technologies(session, repository.id, [SQLALCHEMY, second_use])
    await rebuild_graph(graph, session)

    triples = await read_triples(
        graph, session, demo_users["Vikram"], synced_projects["Payment Gateway"]
    )

    assert triples.count(("technova/payment-gateway", "USES", "SQLAlchemy")) == 1


@pytest.mark.parametrize(
    ("first_name", "shared"),
    [
        ("Rohan", {}),
        (
            "Kavya",
            {
                "sales.csv": ["Deploy Pipeline", "Payment Gateway"],
                "Python": ["Deploy Pipeline", "Payment Gateway"],
                "SQLAlchemy": ["Deploy Pipeline", "Payment Gateway"],
            },
        ),
        (
            "Meera",
            {
                "sales.csv": ["Deploy Pipeline", "Payment Gateway", "Sales Dashboard"],
                "SQLAlchemy": ["Deploy Pipeline", "Payment Gateway"],
                "Python": ["Deploy Pipeline", "Payment Gateway", "Sales Dashboard"],
            },
        ),
    ],
)
async def test_shared_items_name_only_projects_in_scope(
    session: AsyncSession,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    synced_projects: dict[str, Project],
    first_name: str,
    shared: dict[str, list[str]],
) -> None:
    found = await read_shared_names(
        graph, session, demo_users[first_name], synced_projects["Deploy Pipeline"]
    )

    # Compared as lists, because datasets come first and then what the fewest projects share.
    assert list(found.items()) == list(shared.items())


async def test_shared_item_names_team_version_and_file_of_each_use(
    session: AsyncSession,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    synced_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> None:
    # This repository has not been synced yet.
    linked_repositories["Deploy Pipeline"].last_synced_sha = None
    kavya_scope = await resolve_access_scope(session, demo_users["Kavya"])
    project_id = synced_projects["Payment Gateway"].id

    items = await list_shared_items(graph, session, kavya_scope, project_id)

    gateway, pipeline = "technova/payment-gateway", "technova/deploy-pipeline"
    gateway_line = Evidence(gateway, SYNCED_SHA, "src/report.py", 12)
    pipeline_line = Evidence(pipeline, "main", "src/report.py", 12)
    # The project that was asked about comes first.
    assert items[0] == SharedItem(
        "sales.csv",
        DatasetKind.LOCAL_FILE,
        [
            SharedUse("Payment Gateway", "Payments", None, gateway_line),
            SharedUse("Deploy Pipeline", "Platform", None, pipeline_line),
        ],
    )
    manifests = [Evidence(gateway, SYNCED_SHA, "pyproject.toml")]
    manifests.append(Evidence(pipeline, "main", "pyproject.toml"))
    assert items[2] == SharedItem(
        "SQLAlchemy",
        TechnologyCategory.LIBRARY,
        [
            SharedUse("Payment Gateway", "Payments", ">=2.0", manifests[0]),
            SharedUse("Deploy Pipeline", "Platform", ">=2.0", manifests[1]),
        ],
    )


async def test_repository_that_was_just_unlinked_is_gone_before_the_graph_is_updated(
    session: AsyncSession,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    synced_projects: dict[str, Project],
) -> None:
    kavya = demo_users["Kavya"]
    unlinked_project = synced_projects["Payment Gateway"]
    await session.execute(
        delete(ProjectRepository).where(ProjectRepository.project_id == unlinked_project.id)
    )

    triples = await read_triples(graph, session, kavya, unlinked_project)

    assert [kind for _, kind, _ in triples] == [
        "HEADS",
        "MEMBER_OF",
        "OWNS",
        "PART_OF",
        "SUPERVISES",
        "WORKS_ON",
    ]
    # The other project of the supervisor no longer shares anything.
    deploy_pipeline = synced_projects["Deploy Pipeline"]
    assert await read_shared_names(graph, session, kavya, deploy_pipeline) == {}
    # Meera's other two projects still share what the unlinked repository uses too.
    meera = demo_users["Meera"]
    assert await read_shared_names(graph, session, meera, unlinked_project) == {}


async def test_project_that_changed_teams_shows_nothing_until_the_graph_is_updated(
    session: AsyncSession,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    synced_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> None:
    project = synced_projects["Payment Gateway"]
    # Kavya keeps seeing the project's repository, because another project links it too.
    second_link = ProjectRepository(
        project_id=synced_projects["Deploy Pipeline"].id,
        repository_id=linked_repositories["Payment Gateway"].id,
    )
    session.add(second_link)
    await session.flush()
    await rebuild_graph(graph, session)
    # From here on the graph names the wrong team as the project's owner.
    project.team_id = demo_teams["Analytics"].id
    await session.flush()

    # Kavya may not see it any more. Karan may, but not the team that owned it.
    assert await read_triples(graph, session, demo_users["Kavya"], project) == []
    assert await read_triples(graph, session, demo_users["Karan"], project) == []
    for first_name, own_project in (("Kavya", "Deploy Pipeline"), ("Karan", "Sales Dashboard")):
        shared = await read_shared_names(
            graph, session, demo_users[first_name], synced_projects[own_project]
        )
        assert shared == {}


async def test_person_who_changed_teams_is_gone_before_the_graph_is_updated(
    session: AsyncSession,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    synced_projects: dict[str, Project],
) -> None:
    demo_users["Vikram"].team_id = demo_teams["Analytics"].id
    await session.flush()

    triples = await read_triples(
        graph, session, demo_users["Priya"], synced_projects["Payment Gateway"]
    )

    assert triples != []
    assert "Vikram Singh" not in {
        name for source, _, target in triples for name in (source, target)
    }
