"""Publish demo repository stories to the demo GitHub organization (D-47).

Run from the backend folder, with DEMO_GITHUB_TOKEN in .env:
    uv run python -m scripts.publish_demo_repos ../data/demo_repos/payment-service

A repository is published once. The script never changes or deletes a repository that exists:
after a failed run, delete the repository on GitHub and run the script again.
"""

import argparse
import asyncio
import tempfile
from pathlib import Path
from typing import Any

import httpx

from app.config import Settings
from app.github.cloner import GitCommandFailed
from app.github.rate_limit import RateLimitExhausted
from scripts.demo_github import DEMO_ORGANIZATION, DemoGitHub, DemoTokenMissing, read_demo_token
from scripts.demo_history import BuiltHistory, build_history, push
from scripts.demo_story import (
    MAIN_BRANCH,
    PullRequestEntry,
    RepositoryFile,
    RepositoryStory,
    StoryInvalid,
    read_story,
)
from scripts.demo_story_rules import find_story_problems
from scripts.seed_hierarchy import SeedFileInvalid, list_people, read_hierarchy

HIERARCHY_FILE = Path(__file__).resolve().parents[2] / "data" / "seed" / "hierarchy.toml"
# GitHub keeps only the date of a milestone's due time, taken in US Pacific time, so midnight UTC
# would become the day before. Noon UTC is the same date in Pacific time and in India.
MILESTONE_DUE_TIME = "T12:00:00Z"


class PublishFailed(Exception):
    """GitHub refused a step of the publish; the message names the step."""


# A failure after the repository is created leaves it half published.
FAILURES_AFTER_CREATION = (PublishFailed, GitCommandFailed, RateLimitExhausted, httpx.HTTPError)


def read_stories(story_folders: list[Path]) -> list[RepositoryStory]:
    """Read every story and check its rules before any request, so a mistake costs nothing."""
    people = list_people(read_hierarchy(HIERARCHY_FILE))
    stories = [read_story(folder, people) for folder in story_folders]
    problems = [
        f"{story.repository.name}: {problem}"
        for story in stories
        for problem in find_story_problems(story)
    ]
    if problems:
        raise StoryInvalid("\n".join(problems))
    return stories


async def publish_stories(settings: Settings, stories: list[RepositoryStory]) -> None:
    token = read_demo_token(settings)
    async with DemoGitHub(token) as github:
        for story in stories:
            remote_url = f"https://github.com/{full_name(story.repository)}.git"
            print(await publish_story(github, story, remote_url, token))


async def publish_story(
    github: DemoGitHub, story: RepositoryStory, remote_url: str, token: str
) -> str:
    """Publish one story: the repository, its issues, history, pull requests and releases."""
    repository = story.repository
    with tempfile.TemporaryDirectory() as work_folder:
        history = await build_history(story, Path(work_folder) / repository.name)
        await require_new_repository(github, repository)
        await create_repository(github, repository)
        try:
            await set_topics(github, repository)
            milestones = await create_milestones(github, repository)
            await create_issues(github, repository, milestones)
            await push_with_pull_requests(github, story, history, remote_url, token, milestones)
            await close_finished(github, repository, milestones)
            await create_releases(github, repository)
            merged = await count_merged_pull_requests(github, repository)
        except FAILURES_AFTER_CREATION as error:
            raise PublishFailed(
                f"{error}; delete {full_name(repository)} on GitHub, then run the script again"
            ) from error
    return (
        f"{full_name(repository)}: published; commits {len(story.commits)},"
        f" issues {len(repository.issues)}, milestones {len(repository.milestones)},"
        f" releases {len(repository.releases)},"
        f" pull requests merged {merged} of {len(repository.pull_requests)}"
    )


async def require_new_repository(github: DemoGitHub, repository: RepositoryFile) -> None:
    response = await github.send("GET", repository_path(repository))
    if response.status_code == httpx.codes.OK:
        raise PublishFailed(
            f"{full_name(repository)} exists already; the script never changes an existing"
            " repository, so delete it on GitHub to publish it again"
        )
    if response.status_code != httpx.codes.NOT_FOUND:
        raise PublishFailed(describe_refusal("checking whether the repository exists", response))


async def create_repository(github: DemoGitHub, repository: RepositoryFile) -> None:
    details = {"name": repository.name, "description": repository.description, "private": False}
    response = await github.send("POST", f"/orgs/{DEMO_ORGANIZATION}/repos", json=details)
    read_reply(response, "creating the repository")


async def set_topics(github: DemoGitHub, repository: RepositoryFile) -> None:
    topics = {"names": repository.topics}
    response = await github.send("PUT", f"{repository_path(repository)}/topics", json=topics)
    read_reply(response, "setting the topics")


async def create_milestones(github: DemoGitHub, repository: RepositoryFile) -> dict[str, int]:
    """Create the milestones, open until the end, and return GitHub's number for each title."""
    path = f"{repository_path(repository)}/milestones"
    numbers = {}
    for milestone in repository.milestones:
        details = {
            "title": milestone.title,
            "description": milestone.description,
            "due_on": milestone.due_on.isoformat() + MILESTONE_DUE_TIME,
        }
        response = await github.send("POST", path, json=details)
        numbers[milestone.title] = read_reply(response, f"creating {milestone.title}")["number"]
    return numbers


async def create_issues(
    github: DemoGitHub, repository: RepositoryFile, milestones: dict[str, int]
) -> None:
    path = f"{repository_path(repository)}/issues"
    for issue in repository.issues:
        details = {
            "title": issue.title,
            "body": issue.body,
            "labels": issue.labels,
            "milestone": milestones[issue.milestone] if issue.milestone is not None else None,
        }
        response = await github.send("POST", path, json=details)
        number = read_reply(response, f"creating issue #{issue.number}")["number"]
        require_planned_number(number, issue.number)


async def push_with_pull_requests(
    github: DemoGitHub,
    story: RepositoryStory,
    history: BuiltHistory,
    remote_url: str,
    token: str,
    milestones: dict[str, int],
) -> None:
    """Push the history so that each pull request is open on GitHub before its merge arrives."""
    for pull_request in story.repository.pull_requests:
        branch = pull_request.head
        # A merge commit's first parent is main as it was just before the merge.
        main_before_merge = f"{history.merge_shas[branch]}^1:refs/heads/{MAIN_BRANCH}"
        refspecs = [main_before_merge, f"refs/heads/{branch}:refs/heads/{branch}"]
        await push(history.path, remote_url, refspecs, token)
        await open_pull_request(github, story.repository, pull_request, milestones)
    # GitHub marks a pull request as merged when a push brings its commits into the base branch.
    refspecs = [f"refs/heads/{MAIN_BRANCH}:refs/heads/{MAIN_BRANCH}", "refs/tags/*:refs/tags/*"]
    await push(history.path, remote_url, refspecs, token)


async def open_pull_request(
    github: DemoGitHub,
    repository: RepositoryFile,
    pull_request: PullRequestEntry,
    milestones: dict[str, int],
) -> None:
    details = {
        "title": pull_request.title,
        "body": pull_request.body,
        "head": pull_request.head,
        "base": MAIN_BRANCH,
    }
    response = await github.send("POST", f"{repository_path(repository)}/pulls", json=details)
    number = read_reply(response, f"opening pull request #{pull_request.number}")["number"]
    require_planned_number(number, pull_request.number)
    if pull_request.milestone is not None:
        # The pulls endpoint takes no milestone, but every pull request is also an issue.
        milestone = {"milestone": milestones[pull_request.milestone]}
        path = f"{repository_path(repository)}/issues/{number}"
        response = await github.send("PATCH", path, json=milestone)
        read_reply(response, f"setting the milestone of pull request #{number}")


async def close_finished(
    github: DemoGitHub, repository: RepositoryFile, milestones: dict[str, int]
) -> None:
    """Close the issues and milestones that the story finishes, now that its history is in."""
    path = repository_path(repository)
    closed_issue = {"state": "closed", "state_reason": "completed"}
    for issue in repository.issues:
        if issue.state == "closed":
            response = await github.send(
                "PATCH", f"{path}/issues/{issue.number}", json=closed_issue
            )
            read_reply(response, f"closing issue #{issue.number}")
    for milestone in repository.milestones:
        if milestone.state == "closed":
            milestone_path = f"{path}/milestones/{milestones[milestone.title]}"
            response = await github.send("PATCH", milestone_path, json={"state": "closed"})
            read_reply(response, f"closing milestone {milestone.title}")


async def create_releases(github: DemoGitHub, repository: RepositoryFile) -> None:
    # Created in story order, so GitHub shows the story's last release as the latest one.
    path = f"{repository_path(repository)}/releases"
    for release in repository.releases:
        details = {"tag_name": release.tag, "name": release.name, "body": release.body}
        response = await github.send("POST", path, json=details)
        read_reply(response, f"creating release {release.tag}")


async def count_merged_pull_requests(github: DemoGitHub, repository: RepositoryFile) -> int:
    merged = 0
    for pull_request in repository.pull_requests:
        path = f"{repository_path(repository)}/pulls/{pull_request.number}"
        response = await github.send("GET", path)
        if read_reply(response, f"reading pull request #{pull_request.number}")["merged"]:
            merged += 1
    return merged


def require_planned_number(given: int, planned: int) -> None:
    # The story's commit messages and descriptions name issues and pull requests by number, so
    # the publish goes on only while GitHub gives out the numbers the story planned.
    if given != planned:
        raise PublishFailed(f"GitHub numbered #{planned} of the story #{given}")


def read_reply(response: httpx.Response, step: str) -> dict[str, Any]:
    if response.is_error:
        raise PublishFailed(describe_refusal(step, response))
    reply: dict[str, Any] = response.json()
    return reply


def describe_refusal(step: str, response: httpx.Response) -> str:
    # GitHub explains a refusal in the "message" field of a JSON body.
    try:
        message = response.json().get("message", "")
    except ValueError:
        message = ""
    return f"{step}: GitHub answered {response.status_code} {message}".rstrip()


def repository_path(repository: RepositoryFile) -> str:
    return f"/repos/{full_name(repository)}"


def full_name(repository: RepositoryFile) -> str:
    return f"{DEMO_ORGANIZATION}/{repository.name}"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=f"Publish demo repository stories to the {DEMO_ORGANIZATION} organization."
    )
    parser.add_argument(
        "story_folders",
        nargs="+",
        type=Path,
        help="a story folder, such as ../data/demo_repos/payment-service",
    )
    arguments = parser.parse_args()
    try:
        stories = read_stories(arguments.story_folders)
        asyncio.run(publish_stories(Settings(), stories))
    except (StoryInvalid, SeedFileInvalid, DemoTokenMissing, *FAILURES_AFTER_CREATION) as error:
        raise SystemExit(f"Not published: {error}") from None


if __name__ == "__main__":
    main()
