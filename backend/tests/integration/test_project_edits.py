from collections.abc import Callable

import pytest
from httpx import AsyncClient

from app.db.models import Project, Team, User

pytestmark = pytest.mark.anyio

AuthHeader = Callable[[User], dict[str, str]]


async def test_member_adds_a_project_to_their_team_and_joins_it(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    auth_header: AuthHeader,
) -> None:
    rohan = demo_users["Rohan"]
    headers = auth_header(rohan)
    project = {"team_id": demo_teams["Platform"].id, "name": "Search", "declared_progress": 10}

    added = await client.post("/api/projects", json=project, headers=headers)

    assert added.status_code == 201
    assert added.json()["declared_status"] == "planned"
    members = await client.get(f"/api/projects/{added.json()['id']}/members", headers=headers)
    assert [member["id"] for member in members.json()] == [rohan.id]


async def test_manager_adds_a_project_without_joining_it(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    auth_header: AuthHeader,
) -> None:
    headers = auth_header(demo_users["Kavya"])
    project = {"team_id": demo_teams["Payments"].id, "name": "Refunds"}

    added = await client.post("/api/projects", json=project, headers=headers)

    assert added.status_code == 201
    members = await client.get(f"/api/projects/{added.json()['id']}/members", headers=headers)
    assert members.json() == []


async def test_project_cannot_be_added_to_a_team_outside_the_scope(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    auth_header: AuthHeader,
) -> None:
    project = {"team_id": demo_teams["Payments"].id, "name": "Refunds"}

    response = await client.post(
        "/api/projects", json=project, headers=auth_header(demo_users["Rohan"])
    )

    assert response.status_code == 404


async def test_project_names_are_unique_within_a_team(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
) -> None:
    project = {"team_id": demo_teams["Platform"].id, "name": "Deploy Pipeline"}

    response = await client.post(
        "/api/projects", json=project, headers=auth_header(demo_users["Rohan"])
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "This team already has a project with this name"}


@pytest.mark.parametrize(
    ("first_name", "expected_status"),
    [
        ("Rohan", 200),
        ("Aditi", 403),
        ("Vikram", 404),
        ("Kavya", 200),
        ("Arjun", 200),
        ("Rahul", 404),
        ("Meera", 200),
    ],
)
async def test_projects_are_changed_by_their_members_and_their_team_managers(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
    first_name: str,
    expected_status: int,
) -> None:
    project_id = demo_projects["Deploy Pipeline"].id
    changes = {"declared_status": "in_progress", "declared_progress": 40}

    response = await client.patch(
        f"/api/projects/{project_id}", json=changes, headers=auth_header(demo_users[first_name])
    )

    assert response.status_code == expected_status


async def test_changes_are_kept_and_null_clears_the_progress(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
) -> None:
    url = f"/api/projects/{demo_projects['Deploy Pipeline'].id}"
    headers = auth_header(demo_users["Rohan"])
    changes = {"declared_status": "in_progress", "declared_progress": 40, "description": "CI/CD"}

    await client.patch(url, json=changes, headers=headers)
    cleared = await client.patch(url, json={"declared_progress": None}, headers=headers)

    assert cleared.status_code == 200
    stored = (await client.get(url, headers=headers)).json()
    assert stored["declared_status"] == "in_progress"
    assert stored["description"] == "CI/CD"
    assert stored["declared_progress"] is None


@pytest.mark.parametrize(
    "changes",
    [
        {"declared_progress": 101},
        {"declared_progress": -1},
        {"declared_status": "done"},
        {"name": None},
        {"description": " "},
    ],
)
async def test_invalid_project_changes_are_refused(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
    changes: dict[str, object],
) -> None:
    project_id = demo_projects["Deploy Pipeline"].id

    response = await client.patch(
        f"/api/projects/{project_id}", json=changes, headers=auth_header(demo_users["Rohan"])
    )

    assert response.status_code == 422


async def test_project_outside_the_scope_is_not_found(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
) -> None:
    url = f"/api/projects/{demo_projects['Sales Dashboard'].id}"
    headers = auth_header(demo_users["Kavya"])

    project = await client.get(url, headers=headers)
    members = await client.get(f"{url}/members", headers=headers)

    assert project.status_code == members.status_code == 404
