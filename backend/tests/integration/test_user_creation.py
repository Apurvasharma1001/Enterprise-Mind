from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient, Response

from app.db.models import Department, Team, User

pytestmark = pytest.mark.anyio

AuthHeader = Callable[[User], dict[str, str]]
NEW_PERSON = {"email": "dev.patel@technova.test", "full_name": "Dev Patel"}


async def add_user(
    client: AsyncClient, headers: dict[str, str], position: dict[str, Any]
) -> Response:
    return await client.post("/api/users", json=NEW_PERSON | position, headers=headers)


@pytest.mark.parametrize(
    ("first_name", "expected_status"),
    [("Meera", 201), ("Arjun", 201), ("Kavya", 201), ("Rahul", 404), ("Rohan", 403)],
)
async def test_members_are_added_by_the_managers_of_their_team(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    auth_header: AuthHeader,
    first_name: str,
    expected_status: int,
) -> None:
    position = {"role": "member", "team_id": demo_teams["Platform"].id}

    response = await add_user(client, auth_header(demo_users[first_name]), position)

    assert response.status_code == expected_status


async def test_added_member_is_active_with_their_email_in_lower_case(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    auth_header: AuthHeader,
) -> None:
    platform_id = demo_teams["Platform"].id
    person = {"email": "Dev.Patel@TechNova.test", "role": "member", "team_id": platform_id}

    response = await add_user(client, auth_header(demo_users["Kavya"]), person)

    body = response.json()
    assert body["email"] == "dev.patel@technova.test"
    assert body["is_active"] is True
    assert (body["role"], body["team_id"], body["department_id"]) == ("member", platform_id, None)


@pytest.mark.parametrize(
    ("first_name", "expected_status"),
    [("Meera", 201), ("Arjun", 201), ("Nisha", 404), ("Kavya", 403)],
)
async def test_supervisors_are_added_by_the_org_manager_and_the_department_head(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_departments: dict[str, Department],
    auth_header: AuthHeader,
    first_name: str,
    expected_status: int,
) -> None:
    position = {"role": "supervisor", "department_id": demo_departments["Engineering"].id}

    response = await add_user(client, auth_header(demo_users[first_name]), position)

    assert response.status_code == expected_status


@pytest.mark.parametrize(
    ("first_name", "expected_status"),
    [("Arjun", 403), ("Kavya", 403), ("Rahul", 404)],
)
async def test_only_the_org_manager_adds_department_heads(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_departments: dict[str, Department],
    auth_header: AuthHeader,
    first_name: str,
    expected_status: int,
) -> None:
    position = {"role": "department_head", "department_id": demo_departments["Engineering"].id}

    response = await add_user(client, auth_header(demo_users[first_name]), position)

    assert response.status_code == expected_status


async def test_department_keeps_one_active_head(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_departments: dict[str, Department],
    auth_header: AuthHeader,
) -> None:
    position = {"role": "department_head", "department_id": demo_departments["Engineering"].id}

    response = await add_user(client, auth_header(demo_users["Meera"]), position)

    assert response.status_code == 409
    assert response.json() == {"detail": "This department already has an active head"}


async def test_org_manager_replaces_a_department_head(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_departments: dict[str, Department],
    auth_header: AuthHeader,
) -> None:
    headers = auth_header(demo_users["Meera"])
    position = {"role": "department_head", "department_id": demo_departments["Engineering"].id}

    old_head = await client.patch(
        f"/api/users/{demo_users['Arjun'].id}", json={"is_active": False}, headers=headers
    )
    new_head = await add_user(client, headers, position)

    assert old_head.json()["is_active"] is False
    assert new_head.status_code == 201


async def test_emails_are_unique_whatever_their_case(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    auth_header: AuthHeader,
) -> None:
    person = {
        "email": "Aditi.Rao@TechNova.test",
        "role": "member",
        "team_id": demo_teams["Payments"].id,
    }

    response = await add_user(client, auth_header(demo_users["Arjun"]), person)

    assert response.status_code == 409
    assert response.json() == {"detail": "A user with this email already exists"}


# The ids below are never looked up: these requests fail validation first.
@pytest.mark.parametrize(
    "position",
    [
        {"role": "org_manager"},
        {"role": "member"},
        {"role": "member", "team_id": 1, "department_id": 1},
        {"role": "supervisor", "team_id": 1},
    ],
)
async def test_new_users_position_must_fit_their_role(
    client: AsyncClient,
    demo_users: dict[str, User],
    auth_header: AuthHeader,
    position: dict[str, Any],
) -> None:
    response = await add_user(client, auth_header(demo_users["Meera"]), position)

    assert response.status_code == 422
