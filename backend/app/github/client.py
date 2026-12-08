"""Async client for the parts of the GitHub REST API that repository ingestion reads (FR-10)."""

import logging
from typing import Any, Self

import httpx

from app.config import Settings
from app.github.rate_limit import (
    RateLimit,
    RateLimitExhausted,
    check_budget,
    is_rate_limited,
    read_rate_limit,
    read_retry_time,
)
from app.github.repository_facts import (
    GitHubContributor,
    GitHubIssue,
    GitHubMilestone,
    GitHubRelease,
    RepositoryDetails,
    read_contributor,
    read_issue,
    read_milestone,
    read_release,
    read_repository_details,
)
from app.github.repository_url import RepositoryReference

logger = logging.getLogger(__name__)

API_URL = "https://api.github.com"
# The newest version. Its breaking changes leave every endpoint and field read here as they were.
API_VERSION = "2026-03-10"
# GitHub asks clients to name themselves in the User-Agent header.
USER_AGENT = "EnterpriseMind"
REQUEST_TIMEOUT_SECONDS = 30
# The largest page GitHub serves.
PAGE_SIZE = 100
# Ten pages hold the 1,000 newest items of a list, plenty for the demo repositories, and keep one
# large repository from using up the hourly budget.
MAX_PAGES = 10


class GitHubTokenMissing(Exception):
    """GITHUB_TOKEN is not set in .env."""


class RepositoryNotFound(Exception):
    """GitHub shows no repository at this address; private repositories look the same."""


class RepositoryNotPublic(Exception):
    """The token can see the repository, but it is private; only public ones are read (FR-06)."""


class GitHubRequestFailed(Exception):
    """GitHub refused the request or could not answer it."""


class GitHubClient:
    """Reads repository facts from the GitHub REST API, stopping before the budget runs out."""

    def __init__(self, token: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.http = build_http_client(token, transport)
        self.rate_limit: RateLimit | None = None

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exception_details: object) -> None:
        await self.http.aclose()

    async def get_repository(self, repository: RepositoryReference) -> RepositoryDetails:
        """Read the repository's details; a private repository raises RepositoryNotPublic."""
        response = await self.get(f"/repos/{repository.full_name}")
        return read_public_details(repository, response)

    async def get_repository_if_changed(
        self, repository: RepositoryReference, etag: str
    ) -> RepositoryDetails | None:
        """Read the details again, or return None if they have not changed since etag."""
        # A 304 reply to a request with If-None-Match costs no rate limit budget (FR-18).
        headers = {"If-None-Match": etag}
        response = await self.get(f"/repos/{repository.full_name}", headers=headers)
        if response.status_code == httpx.codes.NOT_MODIFIED:
            return None
        return read_public_details(repository, response)

    async def list_languages(self, repository: RepositoryReference) -> dict[str, int]:
        """Return the bytes of code GitHub counts for each language."""
        response = await self.get(f"/repos/{repository.full_name}/languages")
        languages: dict[str, int] = response.json()
        return languages

    async def list_contributors(self, repository: RepositoryReference) -> list[GitHubContributor]:
        """Return the accounts that made commits, with their commit counts."""
        items = await self.list_items(f"/repos/{repository.full_name}/contributors")
        return [read_contributor(item) for item in items]

    async def list_issues(self, repository: RepositoryReference) -> list[GitHubIssue]:
        """Return open and closed issues and pull requests, newest first."""
        items = await self.list_items(f"/repos/{repository.full_name}/issues", {"state": "all"})
        return [read_issue(item) for item in items]

    async def list_releases(self, repository: RepositoryReference) -> list[GitHubRelease]:
        """Return the published releases, newest first."""
        items = await self.list_items(f"/repos/{repository.full_name}/releases")
        return [read_release(item) for item in items]

    async def list_milestones(self, repository: RepositoryReference) -> list[GitHubMilestone]:
        """Return open and closed milestones."""
        items = await self.list_items(f"/repos/{repository.full_name}/milestones", {"state": "all"})
        return [read_milestone(item) for item in items]

    async def list_items(self, path: str, params: dict[str, str] | None = None) -> list[Any]:
        """Read a list page by page through GitHub's Link header, up to MAX_PAGES pages."""
        items: list[Any] = []
        page_url: str | None = path
        page_params: dict[str, str] | None = {**(params or {}), "per_page": str(PAGE_SIZE)}
        pages_read = 0
        while page_url is not None and pages_read < MAX_PAGES:
            response = await self.get(page_url, params=page_params)
            pages_read += 1
            # The contributors of an empty repository come as 204 No Content, with no body.
            if response.status_code == httpx.codes.NO_CONTENT:
                return items
            items.extend(response.json())
            page_url = response.links.get("next", {}).get("url")
            # The next page's address already holds the parameters.
            page_params = None
        if page_url is not None:
            logger.warning("stopped reading %s after %s pages", path, MAX_PAGES)
        return items

    async def get(
        self,
        url: str,
        params: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        """Send a GET request within the rate limit and turn error replies into exceptions."""
        check_budget(self.rate_limit)
        response = await self.http.get(url, params=params, headers=headers)
        self.rate_limit = read_rate_limit(response) or self.rate_limit
        if is_rate_limited(response):
            raise RateLimitExhausted(read_retry_time(response))
        # 451 means GitHub blocked the repository for legal reasons, such as a DMCA takedown.
        if response.status_code in (
            httpx.codes.NOT_FOUND,
            httpx.codes.UNAVAILABLE_FOR_LEGAL_REASONS,
        ):
            raise RepositoryNotFound(f"GitHub has no public repository at {response.url.path}")
        if response.status_code == httpx.codes.UNAUTHORIZED:
            raise GitHubRequestFailed("GitHub rejected GITHUB_TOKEN; it may be wrong or expired")
        if response.is_error:
            raise GitHubRequestFailed(f"GitHub answered {response.status_code} for {response.url}")
        return response


def build_http_client(
    token: str, transport: httpx.AsyncBaseTransport | None = None
) -> httpx.AsyncClient:
    """An HTTP client for api.github.com that sends the token and the headers GitHub asks for."""
    return httpx.AsyncClient(
        base_url=API_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": API_VERSION,
        },
        timeout=REQUEST_TIMEOUT_SECONDS,
        # GitHub redirects requests for a renamed or transferred repository to its new address.
        follow_redirects=True,
        transport=transport,
    )


def read_public_details(
    repository: RepositoryReference, response: httpx.Response
) -> RepositoryDetails:
    body = response.json()
    if body["private"]:
        raise RepositoryNotPublic(f"{repository.full_name} is a private repository")
    return read_repository_details(body, response.headers.get("etag"))


def create_github_client(settings: Settings) -> GitHubClient:
    """Build a client with the token from .env; without one, only calls to GitHub stop."""
    if settings.github_token is None:
        raise GitHubTokenMissing("Set GITHUB_TOKEN in .env to read repositories from GitHub")
    return GitHubClient(settings.github_token.get_secret_value())
