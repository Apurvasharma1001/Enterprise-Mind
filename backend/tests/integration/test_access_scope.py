import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import resolve_access_scope
from app.db.models import Department, Role, Team, User

pytestmark = pytest.mark.anyio


async def scope_names(session: AsyncSession, user: User) -> tuple[set[str], set[str]]:
    """Resolve the user's scope and return the names of its teams and of its departments."""
    scope = await resolve_access_scope(session, user)
    teams = await session.scalars(select(Team.name).where(Team.id.in_(scope.team_ids)))
    departments = await session.scalars(
        select(Department.name).where(Department.id.in_(scope.department_ids))
    )
    return set(teams), set(departments)


async def test_org_manager_scope_is_every_team_and_department(
    session: AsyncSession, demo_users: dict[str, User]
) -> None:
    teams, departments = await scope_names(session, demo_users["Meera"])

    assert teams == {"Platform", "Payments", "Analytics", "Machine Learning"}
    assert departments == {"Engineering", "Data Science"}


async def test_department_head_scope_is_the_teams_of_their_department(
    session: AsyncSession, demo_users: dict[str, User]
) -> None:
    teams, departments = await scope_names(session, demo_users["Arjun"])

    assert teams == {"Platform", "Payments"}
    assert departments == {"Engineering"}


async def test_supervisor_of_two_teams_has_both_in_scope(
    session: AsyncSession, demo_users: dict[str, User]
) -> None:
    teams, departments = await scope_names(session, demo_users["Kavya"])

    assert teams == {"Platform", "Payments"}
    assert departments == {"Engineering"}


async def test_supervisor_scope_leaves_out_another_supervisors_team(
    session: AsyncSession, demo_users: dict[str, User]
) -> None:
    teams, departments = await scope_names(session, demo_users["Rahul"])

    assert teams == {"Analytics"}
    assert departments == {"Data Science"}


async def test_supervisor_without_a_team_has_only_their_department_in_scope(
    session: AsyncSession, demo_users: dict[str, User]
) -> None:
    supervisor = User(
        email="dev.patel@technova.test",
        full_name="Dev Patel",
        role=Role.SUPERVISOR,
        department_id=demo_users["Arjun"].department_id,
    )
    session.add(supervisor)
    await session.flush()

    teams, departments = await scope_names(session, supervisor)

    assert teams == set()
    assert departments == {"Engineering"}


async def test_member_scope_is_their_own_team(
    session: AsyncSession, demo_users: dict[str, User]
) -> None:
    teams, departments = await scope_names(session, demo_users["Rohan"])

    assert teams == {"Platform"}
    assert departments == {"Engineering"}
