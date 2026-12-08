"""Plain records of what the GitHub REST API reports about a repository, read from its JSON."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class RepositoryDetails:
    """What GitHub reports about a repository, named like the columns of the repositories table."""

    github_id: int
    owner: str
    name: str
    url: str
    default_branch: str
    is_archived: bool
    pushed_at: datetime | None
    stars: int
    license: str | None
    size_kb: int
    etag: str | None


@dataclass(frozen=True)
class GitHubContributor:
    login: str
    contributions: int


@dataclass(frozen=True)
class GitHubIssue:
    number: int
    is_pull_request: bool
    title: str
    state: str
    created_at: datetime
    closed_at: datetime | None
    milestone: str | None


@dataclass(frozen=True)
class GitHubRelease:
    tag: str
    published_at: datetime | None


@dataclass(frozen=True)
class GitHubMilestone:
    title: str
    state: str
    open_issues: int
    closed_issues: int
    due_on: datetime | None


def read_repository_details(body: dict[str, Any], etag: str | None) -> RepositoryDetails:
    # GitHub names a license it cannot identify "NOASSERTION", as SPDX does.
    license_body = body["license"]
    return RepositoryDetails(
        github_id=body["id"],
        owner=body["owner"]["login"],
        name=body["name"],
        url=body["html_url"],
        default_branch=body["default_branch"],
        is_archived=body["archived"],
        pushed_at=read_time(body["pushed_at"]),
        stars=body["stargazers_count"],
        license=license_body["spdx_id"] if license_body else None,
        size_kb=body["size"],
        etag=etag,
    )


def read_contributor(body: dict[str, Any]) -> GitHubContributor:
    return GitHubContributor(login=body["login"], contributions=body["contributions"])


def read_issue(body: dict[str, Any]) -> GitHubIssue:
    milestone_body = body["milestone"]
    return GitHubIssue(
        number=body["number"],
        # The issues endpoint also lists pull requests, and only they carry this key.
        is_pull_request="pull_request" in body,
        title=body["title"],
        state=body["state"],
        created_at=datetime.fromisoformat(body["created_at"]),
        closed_at=read_time(body["closed_at"]),
        milestone=milestone_body["title"] if milestone_body else None,
    )


def read_release(body: dict[str, Any]) -> GitHubRelease:
    return GitHubRelease(tag=body["tag_name"], published_at=read_time(body["published_at"]))


def read_milestone(body: dict[str, Any]) -> GitHubMilestone:
    return GitHubMilestone(
        title=body["title"],
        state=body["state"],
        open_issues=body["open_issues"],
        closed_issues=body["closed_issues"],
        due_on=read_time(body["due_on"]),
    )


def read_time(value: str | None) -> datetime | None:
    # GitHub writes times in ISO 8601 with a "Z" for UTC, which fromisoformat reads.
    return datetime.fromisoformat(value) if value is not None else None
