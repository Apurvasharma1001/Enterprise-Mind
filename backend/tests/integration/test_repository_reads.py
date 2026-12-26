import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import AccessScope, resolve_access_scope
from app.db.models import Project, ProjectRepository, Repository, User
from app.db.repositories.projects import (
    get_project_repository,
    get_repository,
    list_project_repositories,
    list_repositories,
)

pytestmark = pytest.mark.anyio


async def listed_names(session: AsyncSession, scope: AccessScope, project: Project) -> list[str]:
    repositories = await list_project_repositories(session, scope, project.id)
    return [repository.name for repository in repositories]


async def names_in_scope(
    session: AsyncSession, scope: AccessScope, *projects: Project
) -> list[str]:
    """The repositories of all projects in scope, or only of those given."""
    project_ids = [project.id for project in projects] if projects else None
    return [repository.name for repository in await list_repositories(session, scope, project_ids)]


async def found_in_scope(
    session: AsyncSession, scope: AccessScope, repositories: dict[str, Repository]
) -> set[str]:
    return {
        repository.name
        for repository in repositories.values()
        if await get_repository(session, scope, repository.id) is not None
    }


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
    assert await names_in_scope(session, scope) == ["deploy-pipeline"]
    assert await found_in_scope(session, scope, linked_repositories) == {"deploy-pipeline"}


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
    assert await names_in_scope(session, scope) == ["deploy-pipeline", "payment-gateway"]
    assert await found_in_scope(session, scope, linked_repositories) == {
        "deploy-pipeline",
        "payment-gateway",
    }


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
    assert await names_in_scope(session, rohan_scope) == ["deploy-pipeline", "sales-dashboard"]
    assert await names_in_scope(session, karan_scope) == ["sales-dashboard"]


async def test_repository_linked_to_two_projects_in_scope_is_listed_once(
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> None:
    shared = linked_repositories["Deploy Pipeline"]
    payment_gateway = demo_projects["Payment Gateway"]
    session.add(ProjectRepository(project_id=payment_gateway.id, repository_id=shared.id))
    await session.flush()
    scope = await resolve_access_scope(session, demo_users["Kavya"])

    assert await names_in_scope(session, scope) == ["deploy-pipeline", "payment-gateway"]
    assert await get_repository(session, scope, shared.id) is shared


async def test_repositories_of_some_projects_are_only_those_in_scope(
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> None:
    scope = await resolve_access_scope(session, demo_users["Kavya"])
    in_scope, out_of_scope = demo_projects["Payment Gateway"], demo_projects["Sales Dashboard"]

    assert await names_in_scope(session, scope, in_scope, out_of_scope) == ["payment-gateway"]
    assert await names_in_scope(session, scope, out_of_scope) == []
    assert await list_repositories(session, scope, project_ids=[]) == []
