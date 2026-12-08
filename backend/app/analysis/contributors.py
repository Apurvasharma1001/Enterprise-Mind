"""Sum up who changed a repository, and which of its files, from its history (FR-15)."""

import re
from dataclasses import dataclass
from datetime import datetime

from app.github.git_history import Commit

# GitHub gives each account the commit address "12345+login@users.noreply.github.com", or
# "login@users.noreply.github.com" for accounts made before July 2017.
NOREPLY_ADDRESS = re.compile(r"(?:\d+\+)?([^@+]+)@users\.noreply\.github\.com")
# GitHub Apps such as dependabot commit as accounts whose login ends in "[bot]". GitHub Actions
# workflows often commit under one of these addresses instead; other github.com addresses
# belong to GitHub's staff, who are people.
BOT_LOGIN_SUFFIX = "[bot]"
WORKFLOW_EMAILS = frozenset({"action@github.com", "github-actions@github.com"})


@dataclass(frozen=True)
class FileModification:
    path: str
    times: int
    last_at: datetime


@dataclass(frozen=True)
class Contributor:
    git_name: str
    # In lower case, as git users write one address in more than one way.
    git_email: str
    # Known only from a GitHub noreply address; other addresses do not name an account.
    github_login: str | None
    # Merge commits count, as in git shortlog, though they change no files of their own.
    commit_count: int
    first_commit_at: datetime
    last_commit_at: datetime
    modified_files: list[FileModification]


def summarize_contributors(history: list[Commit], file_paths: set[str]) -> list[Contributor]:
    """Sum up each author's commits and file changes, most commits first, leaving out bots."""
    commits_of_email: dict[str, list[Commit]] = {}
    for commit in history:
        commits_of_email.setdefault(commit.author_email.lower(), []).append(commit)
    contributors = []
    for email, commits in commits_of_email.items():
        github_login = read_noreply_login(email)
        if not is_automated(email, github_login):
            contributors.append(summarize_author(email, github_login, commits, file_paths))
    return sorted(
        contributors, key=lambda contributor: (-contributor.commit_count, contributor.git_email)
    )


def summarize_author(
    email: str, github_login: str | None, commits: list[Commit], file_paths: set[str]
) -> Contributor:
    """Sum up the commits of one author, which the history lists newest first."""
    # A rebase moves commits in the history but keeps their author times, so the first and
    # last commit come from the times.
    authored_times = [commit.authored_at for commit in commits]
    return Contributor(
        git_name=commits[0].author_name,
        git_email=email,
        github_login=github_login,
        commit_count=len(commits),
        first_commit_at=min(authored_times),
        last_commit_at=max(authored_times),
        modified_files=count_file_changes(commits, file_paths),
    )


def count_file_changes(commits: list[Commit], file_paths: set[str]) -> list[FileModification]:
    """Count how often the commits changed each of the given files, and when they last did."""
    change_times_of_path: dict[str, list[datetime]] = {}
    for commit in commits:
        for path in file_paths.intersection(commit.paths):
            change_times_of_path.setdefault(path, []).append(commit.authored_at)
    return [
        FileModification(path, times=len(change_times), last_at=max(change_times))
        for path, change_times in sorted(change_times_of_path.items())
    ]


def is_automated(email: str, github_login: str | None) -> bool:
    """Tell whether an author is a bot or a workflow rather than a person."""
    is_bot = github_login is not None and github_login.endswith(BOT_LOGIN_SUFFIX)
    return is_bot or email in WORKFLOW_EMAILS


def read_noreply_login(email: str) -> str | None:
    """Return the login in a GitHub noreply address, or None for any other address."""
    match = NOREPLY_ADDRESS.fullmatch(email)
    return match.group(1) if match else None
