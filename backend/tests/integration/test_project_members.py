from collections.abc import Callable

import pytest
from httpx import AsyncClient

from app.db.models import Project, Team, User

pytestmark = pytest.mark.anyio

AuthHeader = Callable[[User], dict[str, str]]


def members_url(project: Project) -> str:
    return f"/api/projects/{project.id}/members"


async def test_team_member_is_added_to_a_project(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
) -> None:
    url = members_url(demo_projects["Deploy Pipeline"])
    headers = auth_header(demo_users["Rohan"])

    added = await client.post(url, json={"user_id": demo_users["Aditi"].id}, headers=headers)

    assert added.status_code == 201
    listed = await client.get(url, headers=headers)
    assert [member["full_name"] for member in listed.json()] == ["Aditi Rao", "Rohan Das"]


@pytest.mark.parametrize("first_name", ["Vikram", "Kavya"])
async def test_only_members_of_the_projects_team_can_join(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
    first_name: str,
) -> None:
    person = demo_users[first_name]

    response = await client.post(
        members_url(demo_projects["Deploy Pipeline"]),
        json={"user_id": person.id},
        headers=auth_header(demo_users["Kavya"]),
    )

    assert response.status_code == 409
    assert response.json() == {
        "detail": f"{person.full_name} is not an active member of the project's team"
    }


async def test_member_cannot_add_someone_outside_their_scope(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
) -> None:
    response = await client.post(
        members_url(demo_projects["Deploy Pipeline"]),
        json={"user_id": demo_users["Vikram"].id},
        headers=auth_header(demo_users["Rohan"]),
    )

    assert response.status_code == 404


async def test_adding_a_project_member_twice_is_a_conflict(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
) -> None:
    rohan = demo_users["Rohan"]

    response = await client.post(
        members_url(demo_projects["Deploy Pipeline"]),
        json={"user_id": rohan.id},
        headers=auth_header(rohan),
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "This person is already a member of the project"}


async def test_project_member_is_removed(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
) -> None:
    url = members_url(demo_projects["Deploy Pipeline"])
    headers = auth_header(demo_users["Kavya"])

    removed = await client.delete(f"{url}/{demo_users['Rohan'].id}", headers=headers)

    assert removed.status_code == 204
    assert (await client.get(url, headers=headers)).json() == []


async def test_removing_someone_who_is_not_a_project_member_is_not_found(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
) -> None:
    url = members_url(demo_projects["Deploy Pipeline"])

    response = await client.delete(
        f"{url}/{demo_users['Aditi'].id}", headers=auth_header(demo_users["Kavya"])
    )

    assert response.status_code == 404


async def test_moving_a_member_to_another_team_ends_their_project_memberships(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
) -> None:
    move = {"role": "member", "team_id": demo_teams["Payments"].id}

    moved = await client.patch(
        f"/api/users/{demo_users['Rohan'].id}", json=move, headers=auth_header(demo_users["Arjun"])
    )

    assert moved.status_code == 200
    members = await client.get(
        members_url(demo_projects["Deploy Pipeline"]), headers=auth_header(demo_users["Kavya"])
    )
    assert members.json() == []
