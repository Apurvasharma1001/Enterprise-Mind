from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db.models import Project, Repository, User
from app.db.repositories.repository_links import MAX_REPOSITORY_SIZE_KB
from tests.github_replies import FakeGitHub, repository_body

pytestmark = pytest.mark.anyio

AuthHeader = Callable[[User], dict[str, str]]
LinkRequest = Callable[[str], Awaitable[Response]]

HELLO_WORLD_URL = "https://github.com/octocat/Hello-World"
NOT_PUBLIC = "GitHub has no public repository at octocat/Hello-World"


@pytest.fixture
def link_as_rohan(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
) -> LinkRequest:
    """Return a function that asks to link an address to Deploy Pipeline, as its member Rohan."""
    url = f"/api/projects/{demo_projects['Deploy Pipeline'].id}/repositories"
    headers = auth_header(demo_users["Rohan"])

    async def link(repository_url: str) -> Response:
        return await client.post(url, json={"url": repository_url}, headers=headers)

    return link


async def count_stored_repositories(session: AsyncSession) -> int | None:
    return await session.scalar(select(func.count()).select_from(Repository))


async def test_address_outside_github_is_refused_before_asking_github(
    link_as_rohan: LinkRequest, fake_github: FakeGitHub
) -> None:
    response = await link_as_rohan("https://gitlab.com/octocat/Hello-World")

    assert response.status_code == 422
    assert fake_github.requests == []


@pytest.mark.parametrize(
    ("status_code", "body", "detail"),
    [
        (200, repository_body(private=True), NOT_PUBLIC),
        (404, {"message": "Not Found"}, NOT_PUBLIC),
        (
            200,
            repository_body(size=MAX_REPOSITORY_SIZE_KB + 1),
            "octocat/Hello-World is larger than the 300 MB limit",
        ),
    ],
    ids=["private", "missing", "too large"],
)
async def test_repository_that_cannot_be_linked_gets_a_clear_message(
    link_as_rohan: LinkRequest,
    session: AsyncSession,
    fake_github: FakeGitHub,
    status_code: int,
    body: object,
    detail: str,
) -> None:
    fake_github.status_code = status_code
    fake_github.body = body

    response = await link_as_rohan(HELLO_WORLD_URL)

    assert response.status_code == 422
    assert response.json() == {"detail": detail}
    assert await count_stored_repositories(session) == 0


async def test_github_rate_limit_asks_the_client_to_retry_after_the_reset(
    link_as_rohan: LinkRequest, fake_github: FakeGitHub
) -> None:
    reset_at = datetime.now(UTC) + timedelta(minutes=30)
    fake_github.status_code = 403
    fake_github.body = {"message": "API rate limit exceeded"}
    fake_github.headers = {
        "x-ratelimit-remaining": "0",
        "x-ratelimit-reset": str(int(reset_at.timestamp())),
    }

    response = await link_as_rohan(HELLO_WORLD_URL)

    assert response.status_code == 503
    assert 0 < int(response.headers["Retry-After"]) <= 30 * 60


async def test_github_server_error_is_a_bad_gateway(
    link_as_rohan: LinkRequest, fake_github: FakeGitHub
) -> None:
    fake_github.status_code = 500
    fake_github.body = {"message": "Server Error"}

    response = await link_as_rohan(HELLO_WORLD_URL)

    assert response.status_code == 502


async def test_link_without_a_github_token_is_unavailable(
    app: FastAPI, link_as_rohan: LinkRequest
) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(github_token=None)

    response = await link_as_rohan(HELLO_WORLD_URL)

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Set GITHUB_TOKEN in .env to read repositories from GitHub"
    }
