from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient, Response

from app.api.field_types import MAX_COMMIT_EMAILS
from app.db.models import User

pytestmark = pytest.mark.anyio

AuthHeader = Callable[[User], dict[str, str]]

TOO_MANY_COMMIT_EMAILS = [f"rohan{number}@personal.test" for number in range(MAX_COMMIT_EMAILS + 1)]


async def change_profile(
    client: AsyncClient, headers: dict[str, str], changes: dict[str, Any]
) -> Response:
    return await client.patch("/api/me", json=changes, headers=headers)


async def test_member_registers_commit_emails_and_reads_them_back(
    client: AsyncClient, demo_users: dict[str, User], auth_header: AuthHeader
) -> None:
    rohan = demo_users["Rohan"]
    # A user's sign-in email counts only once they register it.
    commit_emails = ["rohan@personal.test", rohan.email]

    response = await change_profile(client, auth_header(rohan), {"commit_emails": commit_emails})

    assert response.status_code == 200
    me = await client.get("/api/me", headers=auth_header(rohan))
    assert me.json()["commit_emails"] == ["rohan.das@technova.test", "rohan@personal.test"]


async def test_new_commit_email_list_replaces_the_stored_one(
    client: AsyncClient, demo_users: dict[str, User], auth_header: AuthHeader
) -> None:
    headers = auth_header(demo_users["Rohan"])
    await change_profile(client, headers, {"commit_emails": ["rohan@old.test", "rohan@kept.test"]})

    response = await change_profile(
        client, headers, {"commit_emails": ["rohan@kept.test", "rohan@new.test"]}
    )
    assert response.json()["commit_emails"] == ["rohan@kept.test", "rohan@new.test"]

    response = await change_profile(client, headers, {"commit_emails": []})
    assert response.json()["commit_emails"] == []


async def test_repeated_commit_emails_are_stored_once_in_lower_case(
    client: AsyncClient, demo_users: dict[str, User], auth_header: AuthHeader
) -> None:
    commit_emails = ["Rohan@Personal.test", " rohan@personal.test"]

    response = await change_profile(
        client, auth_header(demo_users["Rohan"]), {"commit_emails": commit_emails}
    )

    assert response.json()["commit_emails"] == ["rohan@personal.test"]


async def test_member_cannot_register_another_users_commit_email(
    client: AsyncClient, demo_users: dict[str, User], auth_header: AuthHeader
) -> None:
    await change_profile(
        client, auth_header(demo_users["Aditi"]), {"commit_emails": ["aditi@personal.test"]}
    )
    headers = auth_header(demo_users["Rohan"])
    await change_profile(client, headers, {"commit_emails": ["rohan@old.test"]})

    response = await change_profile(
        client, headers, {"commit_emails": ["rohan@new.test", "aditi@personal.test"]}
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "aditi@personal.test belongs to another user"}
    me = await client.get("/api/me", headers=headers)
    assert me.json()["commit_emails"] == ["rohan@old.test"]


async def test_member_cannot_register_another_users_sign_in_email(
    client: AsyncClient, demo_users: dict[str, User], auth_header: AuthHeader
) -> None:
    aditi_email = demo_users["Aditi"].email

    response = await change_profile(
        client, auth_header(demo_users["Rohan"]), {"commit_emails": [aditi_email.upper()]}
    )

    assert response.status_code == 409
    assert response.json() == {"detail": f"{aditi_email} belongs to another user"}


async def test_member_cannot_take_another_users_github_username(
    client: AsyncClient, demo_users: dict[str, User], auth_header: AuthHeader
) -> None:
    await change_profile(client, auth_header(demo_users["Aditi"]), {"github_username": "aditi-rao"})

    response = await change_profile(
        client, auth_header(demo_users["Rohan"]), {"github_username": "Aditi-Rao"}
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "A user with this GitHub username already exists"}


async def test_null_removes_the_github_username_and_keeps_the_commit_emails(
    client: AsyncClient, demo_users: dict[str, User], auth_header: AuthHeader
) -> None:
    headers = auth_header(demo_users["Rohan"])
    profile = {"github_username": "rohan-das", "commit_emails": ["rohan@personal.test"]}
    await change_profile(client, headers, profile)

    response = await change_profile(client, headers, {"github_username": None})

    body = response.json()
    assert body["user"]["github_username"] is None
    assert body["commit_emails"] == ["rohan@personal.test"]


@pytest.mark.parametrize(
    "changes",
    [
        {"role": "org_manager"},
        {"commit_emails": TOO_MANY_COMMIT_EMAILS},
        {"commit_emails": ["rohan at personal.test"]},
        {"commit_emails": None},
    ],
)
async def test_profile_update_refuses_other_fields_and_bad_commit_emails(
    client: AsyncClient,
    demo_users: dict[str, User],
    auth_header: AuthHeader,
    changes: dict[str, Any],
) -> None:
    response = await change_profile(client, auth_header(demo_users["Rohan"]), changes)

    assert response.status_code == 422


async def test_managers_do_not_see_a_members_commit_emails(
    client: AsyncClient, demo_users: dict[str, User], auth_header: AuthHeader
) -> None:
    await change_profile(
        client, auth_header(demo_users["Rohan"]), {"commit_emails": ["rohan@personal.test"]}
    )

    response = await client.get("/api/users", headers=auth_header(demo_users["Meera"]))

    assert response.status_code == 200
    assert "rohan@personal.test" not in response.text
