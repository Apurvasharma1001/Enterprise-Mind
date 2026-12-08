import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import AccessScope, resolve_access_scope
from app.db.models import Project, ProjectRepository, Repository, User
from app.db.repositories.projects import get_project_repository, list_project_repositories

pytestmark = pytest.mark.anyio


@pytest.fixture
async def linked_repositories(
    session: AsyncSession, demo_projects: dict[str, Project]
) -> dict[str, Repository]:
    """One repository linked to each demo project, by project name."""
    repositories = {}
    for github_id, (project_name, project) in enumerate(demo_projects.items(), start=1):
        name = project_name.lower().replace(" ", "-")
        repository = Repository(
            github_id=github_id,
            owner="technova",
            name=name,
            url=f"https://github.com/technova/{name}",
            default_branch="main",
            is_archived=False,
            stars=0,
            size_kb=100,
        )
        session.add(repository)
        await session.flush()
        session.add(ProjectRepository(project_id=project.id, repository_id=repository.id))
        repositories[project_name] = repository
    await session.flush()
    return repositories


async def listed_names(session: AsyncSession, scope: AccessScope, project: Project) -> list[str]:
    repositories = await list_project_repositories(session, scope, project.id)
    return [repository.name for repository in repositories]


async def test_member_sees_only_the_repositories_of_their_team_projects(
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> None:
    scope = await resolve_access_scope(session, demo_users["Rohan"])

    listed = {
        name: await listed_names(session, scope, demo_projects[name]) for name in demo_projects
    }

    assert listed == {
        "Deploy Pipeline": ["deploy-pipeline"],
        "Payment Gateway": [],
        "Sales Dashboard": [],
    }


async def test_supervisor_with_two_teams_sees_both_teams_repositories_and_nothing_else(
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> None:
    scope = await resolve_access_scope(session, demo_users["Kavya"])

    listed = {
        name: await listed_names(session, scope, demo_projects[name]) for name in demo_projects
    }
    found = {
        name
        for name, repository in linked_repositories.items()
        if await get_project_repository(session, scope, demo_projects[name].id, repository.id)
        is not None
    }

    assert listed == {
        "Deploy Pipeline": ["deploy-pipeline"],
        "Payment Gateway": ["payment-gateway"],
        "Sales Dashboard": [],
    }
    assert found == {"Deploy Pipeline", "Payment Gateway"}


async def test_repository_shared_by_two_teams_is_seen_only_through_projects_in_scope(
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> None:
    deploy_pipeline = demo_projects["Deploy Pipeline"]
    sales_dashboard = demo_projects["Sales Dashboard"]
    shared = linked_repositories["Sales Dashboard"]
    session.add(ProjectRepository(project_id=deploy_pipeline.id, repository_id=shared.id))
    await session.flush()
    rohan_scope = await resolve_access_scope(session, demo_users["Rohan"])
    karan_scope = await resolve_access_scope(session, demo_users["Karan"])

    assert await listed_names(session, rohan_scope, deploy_pipeline) == [
        "deploy-pipeline",
        "sales-dashboard",
    ]
    assert await listed_names(session, karan_scope, sales_dashboard) == ["sales-dashboard"]
    assert await get_project_repository(session, rohan_scope, sales_dashboard.id, shared.id) is None
