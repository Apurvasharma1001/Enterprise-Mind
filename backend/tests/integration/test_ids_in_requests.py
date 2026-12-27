from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient

from app.db.models import User

pytestmark = pytest.mark.anyio

# One more than PostgreSQL's integer holds. A query with it fails.
TOO_LARGE = 2**31


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", f"/api/projects/{TOO_LARGE}", None),
        ("GET", f"/api/projects/{TOO_LARGE}/facts", None),
        ("DELETE", f"/api/projects/1/members/{TOO_LARGE}", None),
        ("DELETE", f"/api/projects/1/repositories/{TOO_LARGE}", None),
        ("PATCH", f"/api/users/{TOO_LARGE}", {"full_name": "Dev Patel"}),
        ("GET", f"/api/ask/{TOO_LARGE}/trace", None),
        ("PATCH", "/api/teams/1", {"supervisor_id": TOO_LARGE}),
        ("POST", "/api/projects", {"team_id": TOO_LARGE, "name": "Search"}),
    ],
)
async def test_id_that_the_database_cannot_hold_is_refused_like_other_bad_input(
    client: AsyncClient,
    demo_users: dict[str, User],
    auth_header: Callable[[User], dict[str, str]],
    method: str,
    path: str,
    body: dict[str, Any] | None,
) -> None:
    response = await client.request(
        method, path, json=body, headers=auth_header(demo_users["Meera"])
    )

    assert response.status_code == 422
