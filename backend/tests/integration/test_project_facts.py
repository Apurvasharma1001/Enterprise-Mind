from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.completion_signals import ChecklistItem
from app.analysis.contributors import Contributor
from app.analysis.dataset_detector import DetectedDataset
from app.analysis.dataset_rules import DatasetKind, DetectionRule
from app.analysis.file_inventory import InventoryFile
from app.analysis.known_technologies import TechnologyCategory
from app.analysis.technologies import DetectedTechnology, TechnologySource
from app.auth.access_scope import AccessScope, resolve_access_scope
from app.db.models import (
    Project,
    ProjectMember,
    ProjectRepository,
    ProjectStatus,
    Repository,
    Role,
    Team,
    User,
)
from app.github.repository_facts import GitHubIssue, GitHubMilestone, GitHubRelease
from app.knowledge.contributor_links import link_contributors
from app.knowledge.postgres_writer import (
    replace_checklist_items,
    replace_contributors,
    replace_datasets,
    replace_files,
    replace_issues,
    replace_milestones,
    replace_releases,
    replace_technologies,
)
from app.retrieval.evidence import Evidence
from app.retrieval.project_facts import (
    ChecklistFact,
    DatasetFact,
    FoundProject,
    MilestoneFact,
    PersonFact,
    RepositoryFact,
    TechnologyFact,
    find_projects,
    list_datasets,
    list_files,
    list_people,
    list_technologies,
    read_project_state,
)

pytestmark = pytest.mark.anyio

SYNCED_SHA = "4f2a9c1"
SYNCED_AT = datetime(2026, 12, 23, 9, tzinfo=UTC)
AUTUMN = datetime(2026, 10, 5, tzinfo=UTC)
WINTER = datetime(2026, 12, 4, tzinfo=UTC)
ROHAN = "rohan.das@technova.test"
VIKRAM = "vikram.singh@technova.test"
KAVYA = "kavya.iyer@technova.test"
PYTHON = DetectedTechnology(
    "Python", TechnologyCategory.LANGUAGE, None, TechnologySource.LANGUAGES_API, None
)
FASTAPI = DetectedTechnology(
    "FastAPI", TechnologyCategory.FRAMEWORK, ">=0.115", TechnologySource.MANIFEST, "pyproject.toml"
)
SALES = DetectedDataset(
    "sales.csv", DatasetKind.LOCAL_FILE, "src/report.py", 12, DetectionRule.PANDAS_READER
)
PROJECT_READS: dict[str, Callable[[AsyncSession, AccessScope, int], Awaitable[object]]] = {
    "read_project_state": read_project_state,
    "list_people": list_people,
    "list_technologies": list_technologies,
    "list_datasets": list_datasets,
    "list_files": list_files,
}


def author_of(name: str, email: str, commit_count: int, last_commit_at: datetime) -> Contributor:
    return Contributor(name, email, None, commit_count, AUTUMN, last_commit_at, modified_files=[])


def files_at(*paths: str, language: str | None = "Python") -> list[InventoryFile]:
    return [InventoryFile(path, language, 120, None, None) for path in paths]


@pytest.fixture
async def synced_projects(
    session: AsyncSession,
    demo_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> dict[str, Project]:
    """The demo projects after a sync that found facts of every kind in each repository."""
    for repository in linked_repositories.values():
        repository.last_synced_sha = SYNCED_SHA
        repository.last_synced_at = SYNCED_AT
        await replace_files(session, repository.id, files_at("src/report.py"))
        await replace_technologies(session, repository.id, [PYTHON, FASTAPI])
        await replace_datasets(session, repository.id, [SALES])
        await replace_contributors(
            session, repository.id, [author_of("Rohan Das", ROHAN, 3, WINTER)]
        )
    await link_contributors(session)
    return demo_projects


async def scope_of(session: AsyncSession, user: User) -> AccessScope:
    return await resolve_access_scope(session, user)


@pytest.mark.parametrize("read", PROJECT_READS.values(), ids=PROJECT_READS.keys())
async def test_supervisor_with_two_teams_reads_both_teams_projects_and_nothing_else(
    session: AsyncSession,
    demo_users: dict[str, User],
    synced_projects: dict[str, Project],
    read: Callable[[AsyncSession, AccessScope, int], Awaitable[object]],
) -> None:
    kavya_scope = await scope_of(session, demo_users["Kavya"])

    readable = {
        name
        for name, project in synced_projects.items()
        if await read(session, kavya_scope, project.id)
    }

    assert readable == {"Deploy Pipeline", "Payment Gateway"}


@pytest.mark.parametrize("read", PROJECT_READS.values(), ids=PROJECT_READS.keys())
async def test_project_of_another_team_reads_like_one_that_does_not_exist(
    session: AsyncSession,
    demo_users: dict[str, User],
    synced_projects: dict[str, Project],
    read: Callable[[AsyncSession, AccessScope, int], Awaitable[object]],
) -> None:
    # Rohan is in the Platform team. The commits in the Payment Gateway, and a membership that
    # should have been removed, open nothing.
    rohan = demo_users["Rohan"]
    payment_gateway = synced_projects["Payment Gateway"]
    session.add(ProjectMember(project_id=payment_gateway.id, user_id=rohan.id))
    await session.flush()
    rohan_scope = await scope_of(session, rohan)
    unused_id = max(project.id for project in synced_projects.values()) + 1

    out_of_scope = await read(session, rohan_scope, payment_gateway.id)

    assert not out_of_scope
    assert out_of_scope == await read(session, rohan_scope, unused_id)
    assert await read(session, rohan_scope, synced_projects["Deploy Pipeline"].id)


@pytest.mark.parametrize(
    "name",
    ["Payment Gateway", "payment-gateway", "payment_gateway", "PaymentGateway", "gateway-api"],
)
async def test_project_is_found_by_its_name_or_its_repositorys_name_in_any_spelling(
    session: AsyncSession,
    demo_users: dict[str, User],
    synced_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
    name: str,
) -> None:
    linked_repositories["Payment Gateway"].name = "gateway-api"
    vikram_scope = await scope_of(session, demo_users["Vikram"])

    found = await find_projects(session, vikram_scope, name)

    project_id = synced_projects["Payment Gateway"].id
    assert found == [FoundProject(project_id, "Payment Gateway", "Payments")]


async def test_project_is_found_by_the_full_name_of_its_repository(
    session: AsyncSession, demo_users: dict[str, User], synced_projects: dict[str, Project]
) -> None:
    vikram_scope = await scope_of(session, demo_users["Vikram"])

    found = await find_projects(session, vikram_scope, "technova/payment-gateway")

    assert [project.project_name for project in found] == ["Payment Gateway"]


async def test_name_that_two_teams_use_finds_only_the_projects_in_scope(
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    synced_projects: dict[str, Project],
) -> None:
    analytics_project = Project(
        team_id=demo_teams["Analytics"].id,
        name="Payment Gateway",
        created_by=demo_users["Karan"].id,
    )
    session.add(analytics_project)
    await session.flush()

    teams_found = {}
    for person in ("Rohan", "Kavya", "Karan", "Meera"):
        scope = await scope_of(session, demo_users[person])
        found = await find_projects(session, scope, "payment gateway")
        teams_found[person] = [project.team_name for project in found]

    assert teams_found == {
        "Rohan": [],
        "Kavya": ["Payments"],
        "Karan": ["Analytics"],
        "Meera": ["Analytics", "Payments"],
    }


async def test_state_holds_what_is_declared_and_how_far_the_repository_is(
    session: AsyncSession,
    demo_users: dict[str, User],
    synced_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> None:
    project = synced_projects["Payment Gateway"]
    project.declared_status = ProjectStatus.IN_PROGRESS
    project.declared_progress = 80
    repository = linked_repositories["Payment Gateway"]
    repository.pushed_at = SYNCED_AT
    authors = [
        author_of("Rohan Das", ROHAN, 9, AUTUMN),
        author_of("Vikram Singh", VIKRAM, 1, WINTER),
    ]
    await replace_contributors(session, repository.id, authors)
    issues = [
        GitHubIssue(1, False, "Refund a payment", "closed", AUTUMN, WINTER, "v1.0"),
        GitHubIssue(2, False, "Retry callbacks", "open", AUTUMN, None, "v1.1"),
        GitHubIssue(3, True, "Move to PostgreSQL", "open", AUTUMN, None, None),
    ]
    await replace_issues(session, repository.id, issues)
    releases = [GitHubRelease("v1.0.0", WINTER), GitHubRelease("v0.1.0", AUTUMN)]
    await replace_releases(session, repository.id, releases)
    vikram_scope = await scope_of(session, demo_users["Vikram"])

    state = await read_project_state(session, vikram_scope, project.id)

    assert state is not None
    assert (state.declared_status, state.declared_progress) == (ProjectStatus.IN_PROGRESS, 80)
    name = "technova/payment-gateway"
    assert state.repositories == [
        RepositoryFact(name, False, WINTER, SYNCED_AT, SYNCED_AT, 1, 1, "v1.0.0", WINTER)
    ]


async def test_state_lists_the_milestones_and_the_checklist_items_with_their_line(
    session: AsyncSession,
    demo_users: dict[str, User],
    synced_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> None:
    repository = linked_repositories["Payment Gateway"]
    milestones = [
        GitHubMilestone("v1.1", "open", 1, 0, WINTER),
        GitHubMilestone("v1.0", "closed", 0, 1, AUTUMN),
    ]
    await replace_milestones(session, repository.id, milestones)
    item = ChecklistItem("README.md", 26, "Idempotency keys", is_done=False)
    await replace_checklist_items(session, repository.id, [item])
    vikram_scope = await scope_of(session, demo_users["Vikram"])

    state = await read_project_state(session, vikram_scope, synced_projects["Payment Gateway"].id)

    assert state is not None
    name = "technova/payment-gateway"
    assert state.milestones == [
        MilestoneFact(name, "v1.0", False, 0, 1, AUTUMN),
        MilestoneFact(name, "v1.1", True, 1, 0, WINTER),
    ]
    assert state.checklist_items == [
        ChecklistFact("Idempotency keys", False, Evidence(name, SYNCED_SHA, "README.md", 26))
    ]


async def test_state_shows_a_repository_that_is_not_synced_yet(
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> None:
    rohan_scope = await scope_of(session, demo_users["Rohan"])

    state = await read_project_state(session, rohan_scope, demo_projects["Deploy Pipeline"].id)

    assert state is not None
    assert state.repositories == [
        RepositoryFact("technova/deploy-pipeline", False, None, None, None, 0, 0, None, None)
    ]
    assert state.last_commit_at is None


async def test_people_are_marked_as_declared_members_or_as_authors_of_commits(
    session: AsyncSession,
    demo_users: dict[str, User],
    synced_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> None:
    repository = linked_repositories["Payment Gateway"]
    authors = [
        author_of("vikram", VIKRAM, 4, WINTER),
        author_of("Rohan Das", ROHAN, 5, AUTUMN),
        author_of("Kavya Iyer", KAVYA, 1, AUTUMN),
        # One person outside the organization with two addresses.
        author_of("Octo Cat", "octocat@example.com", 2, AUTUMN),
        author_of("Octo Cat", "octocat@users.noreply.github.com", 1, WINTER),
    ]
    await replace_contributors(session, repository.id, authors)
    await link_contributors(session)
    kavya_scope = await scope_of(session, demo_users["Kavya"])

    people = await list_people(session, kavya_scope, synced_projects["Payment Gateway"].id)

    names = ["technova/payment-gateway"]
    assert people == [
        PersonFact("Vikram Singh", Role.MEMBER, "Payments", True, 4, WINTER, names),
        PersonFact("Rohan Das", Role.MEMBER, "Platform", False, 5, AUTUMN, names),
        PersonFact("Octo Cat", None, None, False, 3, WINTER, names),
        PersonFact("Kavya Iyer", Role.SUPERVISOR, None, False, 1, AUTUMN, names),
    ]


async def test_author_whom_the_asking_user_may_not_see_looks_like_somebody_from_outside(
    session: AsyncSession, demo_users: dict[str, User], synced_projects: dict[str, Project]
) -> None:
    # Rohan of the Platform team wrote commits in the Payment Gateway, and Vikram may not see him.
    vikram_scope = await scope_of(session, demo_users["Vikram"])

    people = await list_people(session, vikram_scope, synced_projects["Payment Gateway"].id)

    names = ["technova/payment-gateway"]
    assert people == [
        PersonFact("Vikram Singh", Role.MEMBER, "Payments", True, 0, None, []),
        PersonFact("Rohan Das", None, None, False, 3, WINTER, names),
    ]


async def test_technologies_and_datasets_name_the_file_and_the_commit_that_show_them(
    session: AsyncSession, demo_users: dict[str, User], synced_projects: dict[str, Project]
) -> None:
    rohan_scope = await scope_of(session, demo_users["Rohan"])
    project_id = synced_projects["Deploy Pipeline"].id

    technologies = await list_technologies(session, rohan_scope, project_id)
    datasets = await list_datasets(session, rohan_scope, project_id)

    name = "technova/deploy-pipeline"
    manifest = Evidence(name, SYNCED_SHA, "pyproject.toml")
    assert technologies == [
        TechnologyFact("FastAPI", TechnologyCategory.FRAMEWORK, ">=0.115", manifest),
        # GitHub's language statistics name no file, so the repository itself is the evidence.
        TechnologyFact("Python", TechnologyCategory.LANGUAGE, None, Evidence(name, SYNCED_SHA)),
    ]
    loader_line = Evidence(name, SYNCED_SHA, "src/report.py", 12)
    assert datasets == [DatasetFact("sales.csv", DatasetKind.LOCAL_FILE, loader_line)]


@pytest.mark.parametrize(
    ("language", "folder", "paths"),
    [
        (
            None,
            None,
            ["README.md", "api/tests/test_api.py", "my_tests/run.py", "tests/conftest.py"],
        ),
        ("python", None, ["api/tests/test_api.py", "my_tests/run.py", "tests/conftest.py"]),
        (None, "tests", ["api/tests/test_api.py", "tests/conftest.py"]),
        (None, "/api/tests/", ["api/tests/test_api.py"]),
        ("Python", "Tests", ["api/tests/test_api.py", "tests/conftest.py"]),
        (None, "test", []),
        ("Go", None, []),
    ],
)
async def test_files_are_listed_by_language_and_by_folder_at_any_depth(
    session: AsyncSession,
    demo_users: dict[str, User],
    synced_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
    language: str | None,
    folder: str | None,
    paths: list[str],
) -> None:
    files = files_at("api/tests/test_api.py", "my_tests/run.py", "tests/conftest.py")
    files += files_at("README.md", language="Markdown")
    await replace_files(session, linked_repositories["Deploy Pipeline"].id, files)
    rohan_scope = await scope_of(session, demo_users["Rohan"])
    project_id = synced_projects["Deploy Pipeline"].id

    found = await list_files(session, rohan_scope, project_id, language, folder)

    assert sorted(fact.evidence.path or "" for fact in found) == paths


async def test_facts_of_all_repositories_of_a_project_are_read_and_no_others(
    session: AsyncSession,
    demo_users: dict[str, User],
    synced_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> None:
    # Rohan's project also links the Payment Gateway's repository, which the other team keeps.
    project = synced_projects["Deploy Pipeline"]
    shared_repository = linked_repositories["Payment Gateway"]
    session.add(ProjectRepository(project_id=project.id, repository_id=shared_repository.id))
    await session.flush()
    rohan_scope = await scope_of(session, demo_users["Rohan"])

    [found_project] = await find_projects(session, rohan_scope, "Deploy Pipeline")
    files = await list_files(session, rohan_scope, project.id)
    [rohan] = await list_people(session, rohan_scope, project.id)

    assert found_project.project_id == project.id
    repository_names = ["technova/deploy-pipeline", "technova/payment-gateway"]
    assert [fact.evidence.repository_name for fact in files] == repository_names
    assert (rohan.commit_count, rohan.repository_names) == (6, repository_names)
    assert await list_files(session, rohan_scope, synced_projects["Payment Gateway"].id) == []
