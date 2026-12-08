"""Replies of the GitHub REST API, cut down to the fields the app reads, and a fake GitHub."""

from dataclasses import dataclass, field

import httpx

HELLO_WORLD_ID = 1296269


def repository_body(**changes: object) -> dict[str, object]:
    """A reply to GET /repos/{owner}/{repo} for octocat/Hello-World, with the given changes."""
    return {
        "id": HELLO_WORLD_ID,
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


@dataclass
class FakeGitHub:
    """Stands in for api.github.com: answers every request with one reply and keeps the requests."""

    status_code: int = 200
    body: object = field(default_factory=repository_body)
    headers: dict[str, str] = field(default_factory=dict)
    requests: list[httpx.Request] = field(default_factory=list)

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status_code, json=self.body, headers=self.headers)
