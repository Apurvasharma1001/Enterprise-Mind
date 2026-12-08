"""Check that DEMO_GITHUB_TOKEN reaches the demo organization and may create repositories (D-39).

Run from the backend folder: uv run python -m scripts.check_demo_token
"""

import asyncio

import httpx

from app.config import Settings
from app.github.rate_limit import RateLimitExhausted
from scripts.demo_github import DEMO_ORGANIZATION, DemoGitHub, DemoTokenMissing, create_demo_github

# An empty name is never valid, so GitHub refuses this request with any token, and nothing is
# created. GitHub checks the token's rights before the name: 403 means the token may not create
# repositories, while 422 (the bad name) means it may.
REPOSITORY_CREATION_PROBE = {"name": ""}
# When a fine-grained token lacks a right, GitHub names the permissions it needs in this header.
NEEDED_PERMISSIONS_HEADER = "x-accepted-github-permissions"
# A 403 does not say which of the token's settings is wrong, so the failure names all three.
TOKEN_SETTINGS_TO_CHECK = (
    f"on the token's GitHub page, check that the resource owner is {DEMO_ORGANIZATION},"
    " repository access is All repositories and Administration under Repository permissions"
    " is Read and write"
)
# GitHub sends the expiry time of a token that has one in this header.
EXPIRY_HEADER = "github-authentication-token-expiration"
PERMISSIONS_NOT_CHECKED = (
    "Contents, Issues and Pull requests can only be checked on a repository;"
    " publishing the first demo repository checks them."
)


class DemoCheckFailed(Exception):
    """The token or the organization is not ready; the message says what to fix."""


async def check_demo_access(github: DemoGitHub) -> list[str]:
    """Describe the token's owner, the organization and the right to create repositories."""
    return [
        await describe_token(github),
        await describe_organization(github),
        await describe_repository_creation(github),
    ]


async def describe_token(github: DemoGitHub) -> str:
    response = await github.send("GET", "/user")
    if response.status_code == httpx.codes.UNAUTHORIZED:
        raise DemoCheckFailed("GitHub rejected DEMO_GITHUB_TOKEN; it may be mistyped or expired")
    require_success(response)
    expires_at = response.headers.get(EXPIRY_HEADER, "never")
    return f"token: accepted, belongs to {response.json()['login']}, expires {expires_at}"


async def describe_organization(github: DemoGitHub) -> str:
    response = await github.send("GET", f"/orgs/{DEMO_ORGANIZATION}")
    if response.status_code == httpx.codes.NOT_FOUND:
        raise DemoCheckFailed(f"GitHub has no organization named {DEMO_ORGANIZATION}")
    require_success(response)
    repositories = await github.send("GET", f"/orgs/{DEMO_ORGANIZATION}/repos?per_page=100")
    require_success(repositories)
    return f"organization: {DEMO_ORGANIZATION} found, with {len(repositories.json())} repositories"


async def describe_repository_creation(github: DemoGitHub) -> str:
    response = await github.send(
        "POST", f"/orgs/{DEMO_ORGANIZATION}/repos", json=REPOSITORY_CREATION_PROBE
    )
    if response.status_code == httpx.codes.UNPROCESSABLE_ENTITY:
        return "creating repositories: allowed"
    if response.status_code == httpx.codes.FORBIDDEN:
        header = response.headers.get(NEEDED_PERMISSIONS_HEADER, "administration=write")
        # Semicolons separate permission sets of which any one is enough.
        needed = " or ".join(permission_set.strip() for permission_set in header.split(";"))
        raise DemoCheckFailed(
            f"the token may not create repositories (GitHub accepts {needed});"
            f" {TOKEN_SETTINGS_TO_CHECK}"
        )
    raise DemoCheckFailed(f"GitHub answered {response.status_code} to the repository check")


def require_success(response: httpx.Response) -> None:
    if response.is_error:
        raise DemoCheckFailed(f"GitHub answered {response.status_code} for {response.url.path}")


async def run_check(settings: Settings) -> list[str]:
    async with create_demo_github(settings) as github:
        lines = await check_demo_access(github)
        if github.rate_limit is not None:
            lines.append(f"requests left this hour: {github.rate_limit.remaining}")
    return lines


def main() -> None:
    try:
        lines = asyncio.run(run_check(Settings()))
    except (DemoTokenMissing, DemoCheckFailed, RateLimitExhausted) as error:
        raise SystemExit(f"Demo token not ready: {error}") from None
    print("\n".join([*lines, PERMISSIONS_NOT_CHECKED]))


if __name__ == "__main__":
    main()
