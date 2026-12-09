"""Read a demo repository story: a repository's files and planned history (D-40).

A story folder holds repository.toml, with the repository's description, milestones, issues, pull
requests and releases, and a commits folder with one folder per commit, in history order. Each
commit folder holds commit.toml, with the author, date and message, and the files the commit adds
or changes, at their paths in the repository.
"""

import tomllib
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, StringConstraints, ValidationError

from app.api.field_types import Email
from scripts.seed_hierarchy import PersonSeed

REPOSITORY_FILE = "repository.toml"
COMMITS_FOLDER = "commits"
COMMIT_FILE = "commit.toml"
MAIN_BRANCH = "main"

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
# Repository, branch and tag names become parts of API paths and git arguments. A name may not
# start with a dash, which git would read as an option.
GitName = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9.-]*$")]
# GitHub's rule for topics.
Topic = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,49}$")]
# Every new repository has these labels, so the story's issues can use them without creating any.
Label = Literal[
    "bug",
    "documentation",
    "duplicate",
    "enhancement",
    "good first issue",
    "help wanted",
    "invalid",
    "question",
    "wontfix",
]


class StoryInvalid(Exception):
    """A story file cannot be read, or the story breaks a rule; the message says where."""


class StoryModel(BaseModel):
    # A misspelled key, such as "milestone" for "milestones", is reported instead of being ignored.
    model_config = ConfigDict(extra="forbid")


class CommitFile(StoryModel):
    author: Email
    date: AwareDatetime
    message: Text
    branch: GitName = MAIN_BRANCH
    merge: GitName | None = None
    tag: GitName | None = None
    deleted: list[str] = []


class MilestoneEntry(StoryModel):
    title: Text
    description: Text
    due_on: date
    state: Literal["open", "closed"]


class NumberedEntry(StoryModel):
    """An issue or a pull request; a repository numbers both in one sequence."""

    number: int
    title: Text
    body: Text
    milestone: str | None = None


class IssueEntry(NumberedEntry):
    labels: list[Label] = []
    state: Literal["open", "closed"]


class PullRequestEntry(NumberedEntry):
    head: GitName


class ReleaseEntry(StoryModel):
    tag: GitName
    name: Text
    body: Text


class RepositoryFile(StoryModel):
    name: GitName
    description: Text
    topics: list[Topic]
    milestones: list[MilestoneEntry] = []
    issues: list[IssueEntry] = []
    pull_requests: list[PullRequestEntry] = []
    releases: list[ReleaseEntry] = []


@dataclass(frozen=True)
class StoryCommit:
    folder: Path
    author_name: str
    author_email: str
    date: datetime
    message: str
    branch: str
    merged_branch: str | None
    tag: str | None
    # Paths in the repository, with forward slashes as git writes them.
    changed: list[str]
    deleted: list[str]


@dataclass(frozen=True)
class RepositoryStory:
    repository: RepositoryFile
    commits: list[StoryCommit]


def read_story(story_folder: Path, people: list[PersonSeed]) -> RepositoryStory:
    """Read a story folder, naming each commit's author from the commit emails of people."""
    repository = read_model(story_folder / REPOSITORY_FILE, RepositoryFile)
    authors = {email: person for person in people for email in person.commit_emails}
    commits = [read_commit(folder, authors) for folder in list_commit_folders(story_folder)]
    return RepositoryStory(repository, commits)


def list_commit_folders(story_folder: Path) -> list[Path]:
    commits_folder = story_folder / COMMITS_FOLDER
    try:
        # Folder names start with a two-digit number, so sorting them gives the history order.
        return sorted(path for path in commits_folder.iterdir() if path.is_dir())
    except OSError as error:
        raise StoryInvalid(f"cannot list {commits_folder}: {error}") from error


def read_commit(folder: Path, authors: dict[str, PersonSeed]) -> StoryCommit:
    commit_file = read_model(folder / COMMIT_FILE, CommitFile)
    author = authors.get(commit_file.author)
    if author is None:
        raise StoryInvalid(
            f"{folder.name}: {commit_file.author} is not a commit email of anyone in the hierarchy"
        )
    return StoryCommit(
        folder=folder,
        author_name=author.full_name,
        author_email=commit_file.author,
        date=commit_file.date,
        message=commit_file.message,
        branch=commit_file.branch,
        merged_branch=commit_file.merge,
        tag=commit_file.tag,
        changed=list_changed_files(folder),
        deleted=commit_file.deleted,
    )


def list_changed_files(folder: Path) -> list[str]:
    return sorted(
        path.relative_to(folder).as_posix()
        for path in folder.rglob("*")
        if path.is_file() and path != folder / COMMIT_FILE
    )


def read_model[Model: BaseModel](toml_file: Path, model_type: type[Model]) -> Model:
    try:
        content = tomllib.loads(toml_file.read_text(encoding="utf-8"))
        return model_type.model_validate(content)
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as error:
        raise StoryInvalid(f"{toml_file}: {error}") from error
