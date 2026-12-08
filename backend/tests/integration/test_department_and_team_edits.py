from collections.abc import Callable

import pytest
from httpx import AsyncClient

from app.db.models import Department, Team, User

pytestmark = pytest.mark.anyio

AuthHeader = Callable[[User], dict[str, str]]


@pytest.mark.parametrize(
    ("first_name", "expected_status"),
    [("Meera", 201), ("Arjun", 403), ("Kavya", 403), ("Rohan", 403)],
)
async def test_only_the_org_manager_adds_departments(
    client: AsyncClient,
    demo_users: dict[str, User],
    auth_header: AuthHeader,
    first_name: str,
    expected_status: int,
) -> None:
    headers = auth_header(demo_users[first_name])

    response = await client.post("/api/departments", json={"name": "Research"}, headers=headers)

    assert response.status_code == expected_status


async def test_added_department_is_listed(
    client: AsyncClient, demo_users: dict[str, User], auth_header: AuthHeader
) -> None:
    headers = auth_header(demo_users["Meera"])

    added = await client.post("/api/departments", json={"name": " Research "}, headers=headers)

    assert added.json()["name"] == "Research"
    listed = await client.get("/api/departments", headers=headers)
    assert [department["name"] for department in listed.json()] == [
        "Data Science",
        "Engineering",
        "Research",
    ]


@pytest.mark.parametrize(
    ("first_name", "expected_status"),
    [("Meera", 200), ("Arjun", 403), ("Nisha", 404)],
)
async def test_only_the_org_manager_renames_departments(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_departments: dict[str, Department],
    auth_header: AuthHeader,
    first_name: str,
    expected_status: int,
) -> None:
    engineering_id = demo_departments["Engineering"].id
    headers = auth_header(demo_users[first_name])

    response = await client.patch(
        f"/api/departments/{engineering_id}", json={"name": "Product"}, headers=headers
    )

    assert response.status_code == expected_status


async def test_department_names_are_unique(
    client: AsyncClient, demo_users: dict[str, User], auth_header: AuthHeader
) -> None:
    headers = auth_header(demo_users["Meera"])

    response = await client.post("/api/departments", json={"name": "Engineering"}, headers=headers)

    assert response.status_code == 409
    assert response.json() == {"detail": "A department with this name already exists"}


@pytest.mark.parametrize(
    ("first_name", "expected_status"),
    [("Meera", 201), ("Arjun", 201), ("Nisha", 404), ("Kavya", 403), ("Rohan", 403)],
)
async def test_teams_are_added_by_the_org_manager_and_the_department_head(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_departments: dict[str, Department],
    auth_header: AuthHeader,
    first_name: str,
    expected_status: int,
) -> None:
    team = {
        "department_id": demo_departments["Engineering"].id,
        "name": "Mobile",
        "supervisor_id": demo_users["Kavya"].id,
    }

    response = await client.post(
        "/api/teams", json=team, headers=auth_header(demo_users[first_name])
    )

    assert response.status_code == expected_status


async def test_team_names_are_unique_within_a_department(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_departments: dict[str, Department],
    auth_header: AuthHeader,
) -> None:
    team = {
        "department_id": demo_departments["Engineering"].id,
        "name": "Platform",
        "supervisor_id": demo_users["Kavya"].id,
    }

    response = await client.post("/api/teams", json=team, headers=auth_header(demo_users["Arjun"]))

    assert response.status_code == 409
    assert response.json() == {"detail": "This department already has a team with this name"}


@pytest.mark.parametrize("supervisor_first_name", ["Rahul", "Rohan"])
async def test_team_supervisor_must_be_a_supervisor_of_the_department(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_departments: dict[str, Department],
    auth_header: AuthHeader,
    supervisor_first_name: str,
) -> None:
    supervisor = demo_users[supervisor_first_name]
    team = {
        "department_id": demo_departments["Engineering"].id,
        "name": "Mobile",
        "supervisor_id": supervisor.id,
    }

    response = await client.post("/api/teams", json=team, headers=auth_header(demo_users["Meera"]))

    assert response.status_code == 409
    assert response.json() == {
        "detail": f"{supervisor.full_name} is not an active supervisor of this department"
    }


async def test_department_head_renames_a_team_and_gives_it_another_supervisor(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_departments: dict[str, Department],
    demo_teams: dict[str, Team],
    auth_header: AuthHeader,
) -> None:
    headers = auth_header(demo_users["Arjun"])
    supervisor = {
        "email": "dev.patel@technova.test",
        "full_name": "Dev Patel",
        "role": "supervisor",
        "department_id": demo_departments["Engineering"].id,
    }
    supervisor_id = (await client.post("/api/users", json=supervisor, headers=headers)).json()["id"]
    changes = {"name": "Payments Core", "supervisor_id": supervisor_id}

    response = await client.patch(
        f"/api/teams/{demo_teams['Payments'].id}", json=changes, headers=headers
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Payments Core"
    assert response.json()["supervisor_id"] == supervisor_id


async def test_supervisor_cannot_change_their_own_teams(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    auth_header: AuthHeader,
) -> None:
    response = await client.patch(
        f"/api/teams/{demo_teams['Platform'].id}",
        json={"name": "Core Platform"},
        headers=auth_header(demo_users["Kavya"]),
    )

    assert response.status_code == 403
    assert response.json() == {
        "detail": "Only the Org Manager and the department head can add or change teams"
    }


async def test_team_update_does_not_accept_null(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    auth_header: AuthHeader,
) -> None:
    response = await client.patch(
        f"/api/teams/{demo_teams['Platform'].id}",
        json={"supervisor_id": None},
        headers=auth_header(demo_users["Arjun"]),
    )

    assert response.status_code == 422
