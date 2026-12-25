import asyncio
import logging
from datetime import UTC, datetime

import pytest
from neo4j import AsyncDriver
from neo4j.exceptions import Neo4jError
from sqlalchemy import URL, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.analysis.contributors import Contributor, FileModification
from app.analysis.dataset_detector import DetectedDataset
from app.analysis.dataset_rules import DatasetKind, DetectionRule
from app.analysis.file_inventory import InventoryFile
from app.analysis.known_technologies import TechnologyCategory
from app.analysis.technologies import DetectedTechnology, TechnologySource
from app.db.models import (
    Department,
    ProjectMember,
    ProjectRepository,
    Repository,
    Role,
    Team,
    User,
    UserCommitIdentity,
)
from app.knowledge import graph_writer
from app.knowledge.contributor_links import link_contributors
from app.knowledge.graph_writer import (
    GRAPH_LOCK,
    copy_to_graph,
    create_constraints,
    rebuild_graph,
)
from app.knowledge.postgres_writer import (
    replace_contributors,
    replace_datasets,
    replace_files,
    replace_technologies,
)
from tests.graph_reads import read_connections, read_names, read_properties

pytestmark = pytest.mark.anyio

SPRING = datetime(2026, 4, 2, tzinfo=UTC)
AUTUMN = datetime(2026, 10, 5, tzinfo=UTC)
WINTER = datetime(2026, 12, 4, tzinfo=UTC)
PYTHON = DetectedTechnology(
    "Python", TechnologyCategory.LANGUAGE, None, TechnologySource.LANGUAGES_API, None
)
FASTAPI = DetectedTechnology(
    "FastAPI", TechnologyCategory.FRAMEWORK, ">=0.115", TechnologySource.MANIFEST, "pyproject.toml"
)
SALES = DetectedDataset(
    "sales.csv", DatasetKind.LOCAL_FILE, "src/report.py", 12, DetectionRule.PANDAS_READER
)
# The demo hierarchy, with a project and its repository in three of the four teams.
ORGANIZATION = [
    ("Aditi Rao", "MEMBER_OF", "Platform"),
    ("Analytics", "OWNS", "Sales Dashboard"),
    ("Analytics", "PART_OF", "Data Science"),
    ("Ananya Gupta", "MEMBER_OF", "Machine Learning"),
    ("Arjun Mehta", "HEADS", "Engineering"),
    ("Deploy Pipeline", "HAS_REPOSITORY", "technova/deploy-pipeline"),
    ("Karan Malhotra", "MEMBER_OF", "Analytics"),
    ("Karan Malhotra", "WORKS_ON", "Sales Dashboard"),
    ("Kavya Iyer", "SUPERVISES", "Payments"),
    ("Kavya Iyer", "SUPERVISES", "Platform"),
    ("Machine Learning", "PART_OF", "Data Science"),
    ("Nisha Kapoor", "HEADS", "Data Science"),
    ("Payment Gateway", "HAS_REPOSITORY", "technova/payment-gateway"),
    ("Payments", "OWNS", "Payment Gateway"),
    ("Payments", "PART_OF", "Engineering"),
    ("Platform", "OWNS", "Deploy Pipeline"),
    ("Platform", "PART_OF", "Engineering"),
    ("Priya Nair", "MEMBER_OF", "Payments"),
    ("Rahul Verma", "SUPERVISES", "Analytics"),
    ("Rohan Das", "MEMBER_OF", "Platform"),
    ("Rohan Das", "WORKS_ON", "Deploy Pipeline"),
    ("Sales Dashboard", "HAS_REPOSITORY", "technova/sales-dashboard"),
    ("Sneha Pillai", "SUPERVISES", "Machine Learning"),
    ("Vikram Singh", "MEMBER_OF", "Payments"),
    ("Vikram Singh", "WORKS_ON", "Payment Gateway"),
]


async def store_facts(
    session: AsyncSession,
    repository: Repository,
    paths: list[str],
    technologies: list[DetectedTechnology],
    datasets: list[DetectedDataset],
) -> None:
    """Store what a sync found in the repository, as the analysis-worker does."""
    files = [InventoryFile(path, None, 120, None, None) for path in paths]
    await replace_files(session, repository.id, files)
    await replace_technologies(session, repository.id, technologies)
    await replace_datasets(session, repository.id, datasets)


async def test_copy_holds_the_hierarchy_and_its_projects_with_their_people(
    session: AsyncSession, graph: AsyncDriver, linked_repositories: dict[str, Repository]
) -> None:
    await copy_to_graph(graph, session)

    assert await read_connections(graph) == ORGANIZATION
    # The Org Manager heads no department, so nothing connects to them.
    assert "Meera Krishnan" in await read_names(graph, "Person")


async def test_next_copy_follows_every_change_in_the_organization(
    session: AsyncSession,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    demo_departments: dict[str, Department],
    linked_repositories: dict[str, Repository],
) -> None:
    await copy_to_graph(graph, session)
    demo_teams["Payments"].name = "Billing"
    demo_users["Arjun"].is_active = False
    await session.flush()
    new_head = User(
        email="dev.patel@technova.test",
        full_name="Dev Patel",
        role=Role.DEPARTMENT_HEAD,
        department_id=demo_departments["Engineering"].id,
    )
    session.add(new_head)
    rohan_id = demo_users["Rohan"].id
    await session.execute(delete(ProjectMember).where(ProjectMember.user_id == rohan_id))
    unlinked = linked_repositories["Sales Dashboard"].id
    await session.execute(
        delete(ProjectRepository).where(ProjectRepository.repository_id == unlinked)
    )

    await copy_to_graph(graph, session)

    ended = {
        ("Arjun Mehta", "HEADS", "Engineering"),
        ("Rohan Das", "WORKS_ON", "Deploy Pipeline"),
        ("Sales Dashboard", "HAS_REPOSITORY", "technova/sales-dashboard"),
    }
    renamed = {
        tuple(name.replace("Payments", "Billing") for name in connection)
        for connection in set(ORGANIZATION) - ended
    }
    assert await read_connections(graph) == sorted(
        renamed | {("Dev Patel", "HEADS", "Engineering")}
    )


async def test_commits_of_a_user_add_up_over_their_addresses_and_others_are_left_out(
    session: AsyncSession,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    linked_repositories: dict[str, Repository],
) -> None:
    repository = linked_repositories["Payment Gateway"]
    vikram = demo_users["Vikram"]
    session.add(UserCommitIdentity(email="vikram@home.test", user_id=vikram.id))
    # The file that Vikram changed first was deleted later. Another repository has a file with
    # the same path as the one that is left.
    old_changes = [FileModification("pay.py", 1, SPRING), FileModification("app/pay.py", 1, AUTUMN)]
    other_repository = linked_repositories["Deploy Pipeline"]
    await store_facts(session, other_repository, ["app/pay.py"], [], [])
    authors = [
        Contributor(
            "Vikram Singh",
            vikram.email,
            None,
            4,
            AUTUMN,
            WINTER,
            [FileModification("app/pay.py", 3, WINTER)],
        ),
        Contributor("vikram", "vikram@home.test", None, 2, SPRING, AUTUMN, old_changes),
        Contributor("Octo Cat", "octocat@example.com", None, 9, SPRING, WINTER, old_changes),
    ]
    await store_facts(session, repository, ["app/pay.py"], [], [])
    await replace_contributors(session, repository.id, authors)
    await link_contributors(session)

    await copy_to_graph(graph, session, [repository.id, other_repository.id])

    assert await read_properties(graph, "CONTRIBUTED_TO") == [
        ("technova/payment-gateway", {"commits": 6, "first_at": SPRING, "last_at": WINTER})
    ]
    assert await read_properties(graph, "MODIFIED") == [
        ("app/pay.py", {"times": 4, "last_at": WINTER})
    ]
    assert "Octo Cat" not in await read_names(graph, "Person")


async def test_only_the_given_repository_is_copied_with_the_files_that_show_what_it_uses(
    session: AsyncSession, graph: AsyncDriver, linked_repositories: dict[str, Repository]
) -> None:
    repository = linked_repositories["Deploy Pipeline"]
    paths = ["pyproject.toml", "src/report.py"]
    await store_facts(session, repository, paths, [PYTHON, FASTAPI], [SALES])
    other_repository = linked_repositories["Payment Gateway"]
    await store_facts(session, other_repository, ["app/pay.py"], [FASTAPI], [SALES])

    await copy_to_graph(graph, session, [repository.id])

    assert await read_names(graph, "File") == paths
    assert await read_properties(graph, "CONTAINS") == [(path, {}) for path in paths]
    assert await read_properties(graph, "USES") == [
        ("FastAPI", {"version": ">=0.115", "path": "pyproject.toml"}),
        # GitHub's language statistics name no version and no file.
        ("Python", {}),
    ]
    assert await read_properties(graph, "USES_DATASET") == [
        ("sales.csv", {"path": "src/report.py", "line": 12})
    ]


async def test_next_sync_removes_only_what_the_repository_no_longer_has(
    session: AsyncSession, graph: AsyncDriver, linked_repositories: dict[str, Repository]
) -> None:
    changed = linked_repositories["Deploy Pipeline"]
    unchanged = linked_repositories["Payment Gateway"]
    await store_facts(session, changed, ["old.py", "run.py"], [PYTHON, FASTAPI], [SALES])
    await store_facts(session, unchanged, ["app/pay.py"], [FASTAPI], [])
    await copy_to_graph(graph, session, [changed.id, unchanged.id])
    await store_facts(session, changed, ["run.py"], [], [])

    await copy_to_graph(graph, session, [changed.id])

    found_by_syncs = [
        ("technova/deploy-pipeline", "CONTAINS", "run.py"),
        ("technova/payment-gateway", "CONTAINS", "app/pay.py"),
        ("technova/payment-gateway", "USES", "FastAPI"),
    ]
    assert await read_connections(graph) == sorted([*ORGANIZATION, *found_by_syncs])
    assert await read_names(graph, "File") == ["app/pay.py", "run.py"]
    assert await read_names(graph, "Technology") == ["FastAPI"]
    assert await read_names(graph, "Dataset") == []


async def test_rebuilt_graph_holds_everything_once_and_nothing_that_postgresql_does_not_hold(
    session: AsyncSession, graph: AsyncDriver, linked_repositories: dict[str, Repository]
) -> None:
    for repository in linked_repositories.values():
        await store_facts(session, repository, ["README.md"], [], [])
    await graph.execute_query("CREATE (:Team {id: 0, name: 'Gone'})-[:OWNS]->(:Project {id: 0})")

    await rebuild_graph(graph, session)
    await rebuild_graph(graph, session)

    files = [
        (f"technova/{name}", "CONTAINS", "README.md")
        for name in ("deploy-pipeline", "payment-gateway", "sales-dashboard")
    ]
    assert await read_connections(graph) == sorted([*ORGANIZATION, *files])
    assert "Gone" not in await read_names(graph, "Team")


async def test_notes_of_neo4j_do_not_fill_the_log(
    session: AsyncSession, graph: AsyncDriver, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, "neo4j.notifications")

    await create_constraints(graph)
    await copy_to_graph(graph, session)
    await graph.execute_query("MATCH (node:Unknown)-[:UNKNOWN]->() RETURN node.unknown")

    assert caplog.text == ""


async def test_copy_that_fails_leaves_the_graph_as_it_was(
    session: AsyncSession,
    graph: AsyncDriver,
    demo_teams: dict[str, Team],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await copy_to_graph(graph, session)
    before = await read_connections(graph)
    demo_teams["Payments"].name = "Billing"
    await session.flush()
    monkeypatch.setattr(graph_writer, "DELETE_ORGANIZATION_RELATIONSHIPS", "NOT A QUERY")

    with pytest.raises(Neo4jError):
        await copy_to_graph(graph, session)

    assert await read_connections(graph) == before


async def test_copy_waits_while_another_one_is_running(
    session: AsyncSession,
    graph: AsyncDriver,
    linked_repositories: dict[str, Repository],
    migrated_database_url: URL,
) -> None:
    engine = create_async_engine(migrated_database_url)
    async with engine.connect() as other_copy:
        await other_copy.execute(select(func.pg_advisory_xact_lock(GRAPH_LOCK)))
        copy = asyncio.create_task(copy_to_graph(graph, session))
        # A copy that did not wait would be finished in this time.
        await asyncio.wait({copy}, timeout=0.5)
        assert not copy.done()

        await other_copy.commit()
        await copy
    await engine.dispose()

    assert await read_connections(graph) == ORGANIZATION
