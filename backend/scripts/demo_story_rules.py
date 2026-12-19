"""Rules a demo repository story must follow to be built and published as written (D-47)."""

import itertools
import json
import re
import tomllib
from pathlib import PurePosixPath

from scripts.demo_github import DEMO_ORGANIZATION
from scripts.demo_story import (
    MAIN_BRANCH,
    NumberedEntry,
    RepositoryFile,
    RepositoryStory,
    StoryCommit,
)
from scripts.seed_hierarchy import report_duplicates

# GitHub links "#12" in commit messages and descriptions to issue or pull request 12.
REFERENCE = re.compile(r"#(\d+)\b")
# GitHub's closing keywords, as in "Fixes #12".
CLOSING_REFERENCE = re.compile(
    r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+#(\d+)\b", re.IGNORECASE
)
WORKFLOWS_FOLDER = ".github/workflows/"
GITATTRIBUTES_FILE = ".gitattributes"
SYNTAX_CHECKED_SUFFIXES = (".py", ".toml", ".json", ".ipynb")


def find_story_problems(story: RepositoryStory) -> list[str]:
    """List every rule the story breaks; an empty list means it can be built and published."""
    return [
        *report_date_order(story.commits),
        *report_branch_problems(story.commits),
        *report_pull_request_problems(story),
        *report_numbering_problems(story.repository),
        *report_milestone_problems(story.repository),
        *report_release_problems(story),
        *report_reference_problems(story),
        *report_unreadable_files(story.commits),
        *report_workflow_files(story.commits),
        *report_gitattributes_files(story.commits),
    ]


def report_date_order(commits: list[StoryCommit]) -> list[str]:
    # git log and GitHub list commits by date, so the dates must follow the folder order.
    return [
        f"{later.folder.name}: must be dated after {earlier.folder.name}"
        for earlier, later in itertools.pairwise(commits)
        if later.date <= earlier.date
    ]


def report_branch_problems(commits: list[StoryCommit]) -> list[str]:
    # A branch starts from main and ends with its merge into main, as a pull request does.
    problems = []
    if commits and commits[0].branch != MAIN_BRANCH:
        problems.append(f"{commits[0].folder.name}: the first commit must be on {MAIN_BRANCH}")
    unmerged: set[str] = set()
    merged: set[str] = set()
    for commit in commits:
        name = commit.folder.name
        if commit.merged_branch is None:
            if not commit.changed and not commit.deleted:
                problems.append(f"{name}: changes no files")
            if commit.branch in merged:
                problems.append(f"{name}: branch {commit.branch} was merged already")
            elif commit.branch != MAIN_BRANCH:
                unmerged.add(commit.branch)
        elif commit.branch != MAIN_BRANCH or commit.changed or commit.deleted:
            problems.append(f"{name}: a merge must be made on {MAIN_BRANCH} and change no files")
        elif commit.merged_branch not in unmerged:
            problems.append(f"{name}: branch {commit.merged_branch} has no commits to merge")
        else:
            unmerged.remove(commit.merged_branch)
            merged.add(commit.merged_branch)
    return problems + [f"branch {branch} is never merged" for branch in sorted(unmerged)]


def report_pull_request_problems(story: RepositoryStory) -> list[str]:
    merges = [commit for commit in story.commits if commit.merged_branch is not None]
    merged_branches = [commit.merged_branch for commit in merges]
    pull_requests = story.repository.pull_requests
    # The publish script opens one pull request per merge, in merge order.
    if [pull_request.head for pull_request in pull_requests] != merged_branches:
        return [f"pull requests must be listed once per merge, in merge order: {merged_branches}"]
    problems = []
    for commit, pull_request in zip(merges, pull_requests, strict=True):
        head = f"{DEMO_ORGANIZATION}/{pull_request.head}"
        first_line = f"Merge pull request #{pull_request.number} from {head}"
        if commit.message.splitlines()[0] != first_line:
            problems.append(f"{commit.folder.name}: the message must start with {first_line!r}")
    return problems


def report_numbering_problems(repository: RepositoryFile) -> list[str]:
    # A new repository numbers issues and pull requests in the order they are created, and the
    # publish script creates the issues first.
    numbers = [entry.number for entry in list_numbered(repository)]
    if numbers != list(range(1, len(numbers) + 1)):
        return [f"issues, then pull requests, must be numbered 1 to {len(numbers)} in order"]
    return []


def report_milestone_problems(repository: RepositoryFile) -> list[str]:
    titles = [milestone.title for milestone in repository.milestones]
    return report_duplicates("milestone", titles) + [
        f"#{entry.number}: no milestone is titled {entry.milestone}"
        for entry in list_numbered(repository)
        if entry.milestone is not None and entry.milestone not in titles
    ]


def report_release_problems(story: RepositoryStory) -> list[str]:
    tags = [commit.tag for commit in story.commits if commit.tag is not None]
    release_tags = [release.tag for release in story.repository.releases]
    return [
        *report_duplicates("tag", tags),
        *report_duplicates("release of tag", release_tags),
        *(f"release {tag}: no commit has this tag" for tag in release_tags if tag not in tags),
    ]


def report_reference_problems(story: RepositoryStory) -> list[str]:
    repository = story.repository
    numbers = {entry.number for entry in list_numbered(repository)}
    open_issue_numbers = {issue.number for issue in repository.issues if issue.state == "open"}
    # GitHub closes the issues named after a closing keyword in a commit that reaches main and in
    # the description of a merged pull request.
    closing_texts = [
        *((commit.folder.name, commit.message) for commit in story.commits),
        *((f"pull request #{entry.number}", entry.body) for entry in repository.pull_requests),
    ]
    other_texts = [
        *((f"issue #{issue.number}", issue.body) for issue in repository.issues),
        *((f"release {release.tag}", release.body) for release in repository.releases),
    ]
    problems = [
        f"{label}: #{number} is not an issue or pull request of the story"
        for label, text in closing_texts + other_texts
        for number in find_numbers(REFERENCE, text)
        if number not in numbers
    ]
    return problems + [
        f"{label}: a closing keyword names #{number}, which the story leaves open"
        for label, text in closing_texts
        for number in find_numbers(CLOSING_REFERENCE, text)
        if number in open_issue_numbers
    ]


def report_unreadable_files(commits: list[StoryCommit]) -> list[str]:
    # The story's code is shown on GitHub and read by the analyzers, which skip a manifest they
    # cannot parse, so a file that does not compile or parse is a mistake in the story.
    problems = []
    for commit in commits:
        for path in commit.changed:
            if not path.endswith(SYNTAX_CHECKED_SUFFIXES):
                continue
            text = (commit.folder / path).read_text(encoding="utf-8")
            try:
                if path.endswith(".py"):
                    compile(text, path, "exec")
                elif path.endswith(".toml"):
                    tomllib.loads(text)
                else:
                    # A notebook is a JSON file.
                    json.loads(text)
            except (SyntaxError, tomllib.TOMLDecodeError, json.JSONDecodeError) as error:
                problems.append(f"{commit.folder.name}/{path}: {error}")
    return problems


def report_workflow_files(commits: list[StoryCommit]) -> list[str]:
    # GitHub refuses a push that adds a workflow file unless the token may change workflows,
    # which the demo token may not; a workflow would also run the demo code on every push.
    return [
        f"{commit.folder.name}/{path}: workflow files cannot be published"
        for commit in commits
        for path in commit.changed
        if path.startswith(WORKFLOWS_FOLDER)
    ]


def report_gitattributes_files(commits: list[StoryCommit]) -> list[str]:
    # A story's .gitattributes would also apply to this repository's copy of the story, where it
    # could take off the vendored mark that keeps the story out of this repository's analysis
    # (D-48) or change how git stores the story's files.
    return [
        f"{commit.folder.name}/{path}: .gitattributes files cannot be part of a story"
        for commit in commits
        for path in commit.changed
        if PurePosixPath(path).name == GITATTRIBUTES_FILE
    ]


def list_numbered(repository: RepositoryFile) -> list[NumberedEntry]:
    return [*repository.issues, *repository.pull_requests]


def find_numbers(pattern: re.Pattern[str], text: str) -> list[int]:
    return [int(number) for number in pattern.findall(text)]
