from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Department, Role, Team, User

pytestmark = pytest.mark.anyio

AuthHeader = Callable[[User], dict[str, str]]


async def change_user(
    client: AsyncClient, headers: dict[str, str], user_id: int, changes: dict[str, Any]
) -> Response:
    return await client.patch(f"/api/users/{user_id}", json=changes, headers=headers)


async def test_supervisor_moves_a_member_between_their_teams(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    auth_header: AuthHeader,
) -> None:
    changes = {"role": "member", "team_id": demo_teams["Payments"].id}

    response = await change_user(
        client, auth_header(demo_users["Kavya"]), demo_users["Rohan"].id, changes
    )

    assert response.status_code == 200
    assert response.json()["team_id"] == demo_teams["Payments"].id


async def test_supervisor_cannot_move_a_member_out_of_their_teams(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    auth_header: AuthHeader,
) -> None:
    changes = {"role": "member", "team_id": demo_teams["Analytics"].id}

    response = await change_user(
        client, auth_header(demo_users["Kavya"]), demo_users["Rohan"].id, changes
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Team not found"}


async def test_person_outside_the_scope_is_not_found(
    client: AsyncClient, demo_users: dict[str, User], auth_header: AuthHeader
) -> None:
    response = await change_user(
        client, auth_header(demo_users["Rahul"]), demo_users["Rohan"].id, {"full_name": "R. Das"}
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "User not found"}


@pytest.mark.parametrize(("editor", "person"), [("Rohan", "Aditi"), ("Kavya", "Arjun")])
async def test_teammates_and_managers_are_seen_but_not_changed(
    client: AsyncClient,
    demo_users: dict[str, User],
    auth_header: AuthHeader,
    editor: str,
    person: str,
) -> None:
    response = await change_user(
        client, auth_header(demo_users[editor]), demo_users[person].id, {"full_name": "New Name"}
    )

    assert response.status_code == 403


async def test_only_the_org_manager_changes_roles(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_departments: dict[str, Department],
    auth_header: AuthHeader,
) -> None:
    engineering_id = demo_departments["Engineering"].id
    changes = {"role": "supervisor", "department_id": engineering_id}
    rohan_id = demo_users["Rohan"].id

    by_head = await change_user(client, auth_header(demo_users["Arjun"]), rohan_id, changes)
    by_org_manager = await change_user(client, auth_header(demo_users["Meera"]), rohan_id, changes)

    assert by_head.status_code == 403
    assert by_head.json() == {"detail": "Only the Org Manager can change roles"}
    body = by_org_manager.json()
    assert (body["role"], body["team_id"], body["department_id"]) == (
        "supervisor",
        None,
        engineering_id,
    )


async def test_supervisor_with_teams_cannot_be_deactivated(
    client: AsyncClient, demo_users: dict[str, User], auth_header: AuthHeader
) -> None:
    response = await change_user(
        client, auth_header(demo_users["Arjun"]), demo_users["Kavya"].id, {"is_active": False}
    )

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Kavya Iyer still supervises Payments, Platform;"
        " give those teams another supervisor first"
    }


async def test_supervisor_with_teams_cannot_move_to_another_department(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_departments: dict[str, Department],
    auth_header: AuthHeader,
) -> None:
    changes = {"role": "supervisor", "department_id": demo_departments["Data Science"].id}

    response = await change_user(
        client, auth_header(demo_users["Meera"]), demo_users["Kavya"].id, changes
    )

    assert response.status_code == 409


async def test_supervisor_without_teams_can_be_deactivated(
    client: AsyncClient,
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_departments: dict[str, Department],
    auth_header: AuthHeader,
) -> None:
    supervisor = User(
        email="dev.patel@technova.test",
        full_name="Dev Patel",
        role=Role.SUPERVISOR,
        department_id=demo_departments["Engineering"].id,
    )
    session.add(supervisor)
    await session.flush()

    response = await change_user(
        client, auth_header(demo_users["Arjun"]), supervisor.id, {"is_active": False}
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is False


async def test_nobody_deactivates_themselves_or_changes_their_own_role(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    auth_header: AuthHeader,
) -> None:
    # The Org Manager is the one role whose rights would otherwise cover their own account.
    meera_id = demo_users["Meera"].id
    headers = auth_header(demo_users["Meera"])
    new_position = {"role": "member", "team_id": demo_teams["Platform"].id}

    deactivation = await change_user(client, headers, meera_id, {"is_active": False})
    role_change = await change_user(client, headers, meera_id, new_position)

    assert deactivation.status_code == role_change.status_code == 403


# The ids below are never looked up: these requests fail validation first.
@pytest.mark.parametrize(
    "changes",
    [{"team_id": 1}, {"department_id": 1}, {"email": None}, {"role": None}, {"is_active": None}],
)
async def test_move_without_a_role_and_null_values_are_rejected(
    client: AsyncClient,
    demo_users: dict[str, User],
    auth_header: AuthHeader,
    changes: dict[str, Any],
) -> None:
    response = await change_user(
        client, auth_header(demo_users["Meera"]), demo_users["Rohan"].id, changes
    )

    assert response.status_code == 422
