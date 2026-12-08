import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import AccessScope, resolve_access_scope
from app.db.models import Project, User
from app.db.repositories.projects import get_project, list_project_members, list_projects

pytestmark = pytest.mark.anyio


async def listed_names(session: AsyncSession, scope: AccessScope) -> list[str]:
    return [project.name for project in await list_projects(session, scope)]


async def test_member_sees_only_their_team_projects(
    session: AsyncSession, demo_users: dict[str, User], demo_projects: dict[str, Project]
) -> None:
    scope = await resolve_access_scope(session, demo_users["Rohan"])

    assert await listed_names(session, scope) == ["Deploy Pipeline"]


async def test_supervisor_with_two_teams_sees_both_teams_projects_and_nothing_else(
    session: AsyncSession, demo_users: dict[str, User], demo_projects: dict[str, Project]
) -> None:
    scope = await resolve_access_scope(session, demo_users["Kavya"])

    found = {
        name
        for name, project in demo_projects.items()
        if await get_project(session, scope, project.id) is not None
    }
    assert await listed_names(session, scope) == ["Deploy Pipeline", "Payment Gateway"]
    assert found == {"Deploy Pipeline", "Payment Gateway"}


async def test_department_head_and_org_manager_see_the_projects_below_them(
    session: AsyncSession, demo_users: dict[str, User], demo_projects: dict[str, Project]
) -> None:
    nisha_scope = await resolve_access_scope(session, demo_users["Nisha"])
    meera_scope = await resolve_access_scope(session, demo_users["Meera"])

    assert await listed_names(session, nisha_scope) == ["Sales Dashboard"]
    assert await listed_names(session, meera_scope) == [
        "Deploy Pipeline",
        "Payment Gateway",
        "Sales Dashboard",
    ]


async def test_project_members_are_listed_only_within_the_scope(
    session: AsyncSession, demo_users: dict[str, User], demo_projects: dict[str, Project]
) -> None:
    sales_dashboard_id = demo_projects["Sales Dashboard"].id
    rahul_scope = await resolve_access_scope(session, demo_users["Rahul"])
    kavya_scope = await resolve_access_scope(session, demo_users["Kavya"])

    members = await list_project_members(session, rahul_scope, sales_dashboard_id)

    assert [member.full_name for member in members] == ["Karan Malhotra"]
    assert await list_project_members(session, kavya_scope, sales_dashboard_id) == []
