from collections.abc import Callable

import httpx
import pytest

from scripts.check_demo_token import DemoCheckFailed, check_demo_access
from scripts.demo_github import DemoGitHub

pytestmark = pytest.mark.anyio

TOKEN = "github_pat_test_value"
Replies = dict[tuple[str, str], httpx.Response]


def ready_replies() -> Replies:
    """GitHub's replies to a token that is accepted, in an empty organization it may create in."""
    expiry = {"github-authentication-token-expiration": "2027-01-07 10:00:00 +0530"}
    return {
        ("GET", "/user"): httpx.Response(200, json={"login": "demo-owner"}, headers=expiry),
        ("GET", "/orgs/technova-demo"): httpx.Response(200, json={"login": "technova-demo"}),
        ("GET", "/orgs/technova-demo/repos"): httpx.Response(200, json=[]),
        ("POST", "/orgs/technova-demo/repos"): httpx.Response(422, json={"message": "Invalid"}),
    }


def answer_from(replies: Replies) -> Callable[[httpx.Request], httpx.Response]:
    def answer(request: httpx.Request) -> httpx.Response:
        return replies[(request.method, request.url.path)]

    return answer


async def check_with(replies: Replies) -> list[str]:
    transport = httpx.MockTransport(answer_from(replies))
    # The fake has no rate limit, so writes need no pause.
    async with DemoGitHub(TOKEN, transport=transport, write_pause=0) as github:
        return await check_demo_access(github)


async def test_ready_token_reports_its_owner_the_organization_and_repository_creation() -> None:
    lines = await check_with(ready_replies())

    assert lines == [
        "token: accepted, belongs to demo-owner, expires 2027-01-07 10:00:00 +0530",
        "organization: technova-demo found, with 0 repositories",
        "creating repositories: allowed",
    ]
    assert not any(TOKEN in line for line in lines)


async def test_token_without_creation_rights_names_the_permissions_and_settings() -> None:
    needed = {"x-accepted-github-permissions": "administration=write; repository_creation=write"}
    replies = ready_replies()
    replies[("POST", "/orgs/technova-demo/repos")] = httpx.Response(403, headers=needed)

    with pytest.raises(DemoCheckFailed) as failure:
        await check_with(replies)

    message = str(failure.value)
    assert "GitHub accepts administration=write or repository_creation=write" in message
    assert "resource owner is technova-demo" in message


async def test_rejected_token_stops_the_check() -> None:
    replies = ready_replies()
    replies[("GET", "/user")] = httpx.Response(401, json={"message": "Bad credentials"})

    with pytest.raises(DemoCheckFailed, match="rejected DEMO_GITHUB_TOKEN"):
        await check_with(replies)


async def test_missing_organization_stops_the_check() -> None:
    replies = ready_replies()
    replies[("GET", "/orgs/technova-demo")] = httpx.Response(404, json={"message": "Not Found"})

    with pytest.raises(DemoCheckFailed, match="no organization named technova-demo"):
        await check_with(replies)
