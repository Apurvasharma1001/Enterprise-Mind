from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.config import Settings
from app.github.client import (
    MAX_PAGES,
    GitHubClient,
    GitHubRequestFailed,
    GitHubTokenMissing,
    RepositoryNotFound,
    RepositoryNotPublic,
    create_github_client,
)
from app.github.rate_limit import RATE_LIMIT_RESERVE, RateLimitExhausted
from app.github.repository_facts import (
    GitHubContributor,
    GitHubMilestone,
    GitHubRelease,
    RepositoryDetails,
)
from app.github.repository_url import RepositoryReference

pytestmark = pytest.mark.anyio

HELLO_WORLD = RepositoryReference(owner="octocat", name="Hello-World")
API_PATH = "/repos/octocat/Hello-World"

Handler = Callable[[httpx.Request], httpx.Response]


def make_client(handler: Handler) -> GitHubClient:
    # MockTransport answers every request with the handler instead of sending it to GitHub.
    return GitHubClient("test-token", transport=httpx.MockTransport(handler))


def repository_body(**changes: object) -> dict[str, object]:
    """A reply to GET /repos/{owner}/{repo}, cut down to the fields the client reads."""
    return {
        "name": "Hello-World",
        "owner": {"login": "octocat"},
        "html_url": "https://github.com/octocat/Hello-World",
        "private": False,
        "archived": False,
        "default_branch": "master",
        "pushed_at": "2024-03-01T10:00:00Z",
        "stargazers_count": 80,
        "license": {"spdx_id": "MIT"},
        "size": 108,
    } | changes


def issue_body(number: int, *, is_pull_request: bool = False) -> dict[str, object]:
    body: dict[str, object] = {
        "number": number,
        "title": f"Issue {number}",
        "state": "open",
        "created_at": "2024-03-01T10:00:00Z",
        "closed_at": None,
        "milestone": None,
    }
    if is_pull_request:
        body["pull_request"] = {"url": f"https://api.github.com{API_PATH}/pulls/{number}"}
    return body


def rate_limit_headers(remaining: int, reset_at: datetime) -> dict[str, str]:
    return {
        "x-ratelimit-remaining": str(remaining),
        "x-ratelimit-reset": str(int(reset_at.timestamp())),
    }


def reply_with(
    status_code: int, body: object = None, headers: dict[str, str] | None = None
) -> Handler:
    return lambda request: httpx.Response(status_code, json=body, headers=headers)


async def test_repository_details_are_read_with_the_token() -> None:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json=repository_body(), headers={"etag": '"v1"'})

    async with make_client(handler) as github:
        details = await github.get_repository(HELLO_WORLD)

    assert details == RepositoryDetails(
        owner="octocat",
        name="Hello-World",
        url="https://github.com/octocat/Hello-World",
        default_branch="master",
        is_archived=False,
        pushed_at=datetime(2024, 3, 1, 10, 0, tzinfo=UTC),
        stars=80,
        license="MIT",
        size_kb=108,
        etag='"v1"',
    )
    assert sent[0].url.path == API_PATH
    assert sent[0].headers["Authorization"] == "Bearer test-token"


async def test_unchanged_repository_gives_none_for_its_etag() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.headers.get("If-None-Match") == '"v1"':
            return httpx.Response(304)
        return httpx.Response(200, json=repository_body())

    async with make_client(handler) as github:
        assert await github.get_repository(HELLO_WORLD, etag='"v1"') is None


async def test_private_repository_is_refused() -> None:
    async with make_client(reply_with(200, repository_body(private=True))) as github:
        with pytest.raises(RepositoryNotPublic):
            await github.get_repository(HELLO_WORLD)


async def test_missing_repository_is_not_found() -> None:
    async with make_client(reply_with(404, {"message": "Not Found"})) as github:
        with pytest.raises(RepositoryNotFound):
            await github.get_repository(HELLO_WORLD)


async def test_rejected_token_names_the_setting_to_fix() -> None:
    async with make_client(reply_with(401, {"message": "Bad credentials"})) as github:
        with pytest.raises(GitHubRequestFailed, match="GITHUB_TOKEN"):
            await github.get_repository(HELLO_WORLD)


async def test_issues_are_read_from_every_page_and_pull_requests_are_marked() -> None:
    sent: list[httpx.Request] = []
    second_page = f"https://api.github.com{API_PATH}/issues?state=all&per_page=100&page=2"

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        if request.url.params.get("page") == "2":
            return httpx.Response(200, json=[issue_body(1)])
        link = f'<{second_page}>; rel="next"'
        return httpx.Response(
            200, json=[issue_body(2, is_pull_request=True)], headers={"link": link}
        )

    async with make_client(handler) as github:
        issues = await github.list_issues(HELLO_WORLD)

    assert [(issue.number, issue.is_pull_request) for issue in issues] == [(2, True), (1, False)]
    assert dict(sent[0].url.params) == {"state": "all", "per_page": "100"}
    assert str(sent[1].url) == second_page


async def test_long_list_stops_after_the_page_limit() -> None:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        next_page = f"https://api.github.com{API_PATH}/releases?page={len(sent) + 1}"
        release = {"tag_name": f"v{len(sent)}", "published_at": None}
        return httpx.Response(200, json=[release], headers={"link": f'<{next_page}>; rel="next"'})

    async with make_client(handler) as github:
        releases = await github.list_releases(HELLO_WORLD)

    assert len(sent) == len(releases) == MAX_PAGES


async def test_client_stops_before_using_the_reserve() -> None:
    sent: list[httpx.Request] = []
    reset_at = datetime.now(UTC) + timedelta(minutes=30)

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        headers = rate_limit_headers(RATE_LIMIT_RESERVE, reset_at)
        return httpx.Response(200, json={"Python": 5120}, headers=headers)

    async with make_client(handler) as github:
        await github.list_languages(HELLO_WORLD)
        with pytest.raises(RateLimitExhausted) as raised:
            await github.list_languages(HELLO_WORLD)

    assert len(sent) == 1
    assert raised.value.retry_at == reset_at.replace(microsecond=0)


async def test_rate_limited_reply_gives_the_reset_time() -> None:
    reset_at = datetime.now(UTC) + timedelta(minutes=30)
    headers = rate_limit_headers(0, reset_at)

    async with make_client(reply_with(403, {}, headers=headers)) as github:
        with pytest.raises(RateLimitExhausted) as raised:
            await github.get_repository(HELLO_WORLD)

    assert raised.value.retry_at == reset_at.replace(microsecond=0)


async def test_forbidden_without_rate_limit_headers_is_a_refusal() -> None:
    async with make_client(reply_with(403, {"message": "Forbidden"})) as github:
        with pytest.raises(GitHubRequestFailed):
            await github.get_repository(HELLO_WORLD)


async def test_empty_repository_has_no_contributors() -> None:
    async with make_client(reply_with(204)) as github:
        assert await github.list_contributors(HELLO_WORLD) == []


async def test_contributors_releases_and_milestones_are_read() -> None:
    replies = {
        f"{API_PATH}/contributors": [{"login": "octocat", "contributions": 32}],
        f"{API_PATH}/releases": [{"tag_name": "v1.0", "published_at": "2024-03-05T09:00:00Z"}],
        f"{API_PATH}/milestones": [
            {
                "title": "v1.0",
                "state": "closed",
                "open_issues": 0,
                "closed_issues": 4,
                "due_on": None,
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=replies[request.url.path])

    async with make_client(handler) as github:
        contributors = await github.list_contributors(HELLO_WORLD)
        releases = await github.list_releases(HELLO_WORLD)
        milestones = await github.list_milestones(HELLO_WORLD)

    assert contributors == [GitHubContributor(login="octocat", contributions=32)]
    assert releases == [GitHubRelease(tag="v1.0", published_at=datetime(2024, 3, 5, 9, tzinfo=UTC))]
    assert milestones == [
        GitHubMilestone(title="v1.0", state="closed", open_issues=0, closed_issues=4, due_on=None)
    ]


def test_client_needs_a_github_token() -> None:
    with pytest.raises(GitHubTokenMissing):
        create_github_client(Settings(github_token=None))
