from collections.abc import Sequence

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import resolve_access_scope
from app.db.models import Department, Role, Team, User
from app.db.repositories.hierarchy import (
    get_department,
    get_team,
    get_user,
    list_departments,
    list_supervised_team_names,
    list_teams,
    list_users,
)

pytestmark = pytest.mark.anyio


def names(rows: Sequence[Department | Team]) -> list[str]:
    return [row.name for row in rows]


def first_names(users: Sequence[User]) -> set[str]:
    return {user.full_name.split()[0] for user in users}


async def test_member_sees_their_team_and_the_managers_above_them(
    session: AsyncSession, demo_users: dict[str, User]
) -> None:
    scope = await resolve_access_scope(session, demo_users["Rohan"])

    assert names(await list_teams(session, scope)) == ["Platform"]
    assert names(await list_departments(session, scope)) == ["Engineering"]
    assert first_names(await list_users(session, scope)) == {
        "Rohan",
        "Aditi",
        "Kavya",
        "Arjun",
        "Meera",
    }


async def test_supervisor_with_two_teams_sees_both_and_nothing_else(
    session: AsyncSession, demo_users: dict[str, User]
) -> None:
    scope = await resolve_access_scope(session, demo_users["Kavya"])

    assert names(await list_teams(session, scope)) == ["Payments", "Platform"]
    assert names(await list_departments(session, scope)) == ["Engineering"]
    assert first_names(await list_users(session, scope)) == {
        "Kavya",
        "Rohan",
        "Aditi",
        "Vikram",
        "Priya",
        "Arjun",
        "Meera",
    }


async def test_supervisor_does_not_see_another_supervisors_team(
    session: AsyncSession, demo_users: dict[str, User]
) -> None:
    scope = await resolve_access_scope(session, demo_users["Rahul"])

    assert names(await list_teams(session, scope)) == ["Analytics"]
    assert first_names(await list_users(session, scope)) == {"Rahul", "Karan", "Nisha", "Meera"}


async def test_department_head_sees_their_department_and_not_the_other(
    session: AsyncSession, demo_users: dict[str, User]
) -> None:
    scope = await resolve_access_scope(session, demo_users["Arjun"])

    assert names(await list_teams(session, scope)) == ["Payments", "Platform"]
    assert names(await list_departments(session, scope)) == ["Engineering"]
    assert first_names(await list_users(session, scope)) == {
        "Arjun",
        "Kavya",
        "Rohan",
        "Aditi",
        "Vikram",
        "Priya",
        "Meera",
    }


async def test_org_manager_sees_the_whole_organization(
    session: AsyncSession, demo_users: dict[str, User]
) -> None:
    scope = await resolve_access_scope(session, demo_users["Meera"])

    assert names(await list_teams(session, scope)) == [
        "Analytics",
        "Machine Learning",
        "Payments",
        "Platform",
    ]
    assert names(await list_departments(session, scope)) == ["Data Science", "Engineering"]
    assert first_names(await list_users(session, scope)) == set(demo_users)


async def test_only_the_department_head_sees_a_supervisor_who_has_no_team_yet(
    session: AsyncSession, demo_users: dict[str, User]
) -> None:
    session.add(
        User(
            email="dev.patel@technova.test",
            full_name="Dev Patel",
            role=Role.SUPERVISOR,
            department_id=demo_users["Arjun"].department_id,
        )
    )
    await session.flush()

    for first_name, sees_dev in (("Arjun", True), ("Kavya", False), ("Nisha", False)):
        scope = await resolve_access_scope(session, demo_users[first_name])
        assert ("Dev" in first_names(await list_users(session, scope))) is sees_dev


async def test_supervisor_with_two_teams_can_look_up_both_and_nothing_else(
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    demo_departments: dict[str, Department],
) -> None:
    scope = await resolve_access_scope(session, demo_users["Kavya"])

    found_teams = {
        name
        for name, team in demo_teams.items()
        if await get_team(session, scope, team.id) is not None
    }
    found_departments = {
        name
        for name, department in demo_departments.items()
        if await get_department(session, scope, department.id) is not None
    }
    found_users = {
        name
        for name, user in demo_users.items()
        if await get_user(session, scope, user.id) is not None
    }
    assert found_teams == {"Platform", "Payments"}
    assert found_departments == {"Engineering"}
    assert found_users == {"Kavya", "Rohan", "Aditi", "Vikram", "Priya", "Arjun", "Meera"}


async def test_supervised_team_names_stay_within_the_scope(
    session: AsyncSession, demo_users: dict[str, User]
) -> None:
    kavya_id = demo_users["Kavya"].id
    arjun_scope = await resolve_access_scope(session, demo_users["Arjun"])
    nisha_scope = await resolve_access_scope(session, demo_users["Nisha"])

    assert await list_supervised_team_names(session, arjun_scope, kavya_id) == [
        "Payments",
        "Platform",
    ]
    assert await list_supervised_team_names(session, nisha_scope, kavya_id) == []
