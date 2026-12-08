from collections.abc import Sequence

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import resolve_access_scope
from app.db.models import Department, Team, User
from app.db.repositories.hierarchy import list_departments, list_teams, list_users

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
