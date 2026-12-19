import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import pytest

from app.github.cloner import build_git_environment
from scripts.demo_github import DemoGitHub
from scripts.demo_story import StoryInvalid
from scripts.publish_demo_repos import PublishFailed, publish_story, read_stories
from tests.demo_stories import TINY_STORY, read_tiny_story

pytestmark = pytest.mark.anyio

REPOSITORY_PATH = "/repos/technova-demo/tiny-service"
# The branch of the tiny story's only pull request.
PULL_REQUEST_BRANCH = "add-greeting"


def run_in_remote(remote: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *arguments], cwd=remote, env=build_git_environment(), capture_output=True, text=True
    )


def read_refs(remote: Path) -> dict[str, str]:
    output = run_in_remote(remote, "show-ref").stdout
    return {ref: sha for sha, ref in (line.split() for line in output.splitlines())}


@dataclass
class FakeGitHub:
    """Answers the publish requests as GitHub does for a new repository, and records them."""

    # The bare repository the history is pushed to, in place of github.com.
    remote: Path
    repository_exists: bool = False
    # A repository numbers its issues and pull requests in one sequence.
    next_issue_number: int = 1
    next_milestone_number: int = 1
    requests: list[tuple[str, str, object]] = field(default_factory=list)
    refs_when_pull_request_opened: dict[str, str] = field(default_factory=dict)

    def answer(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        self.requests.append((request.method, request.url.path, body))
        method, path = request.method, request.url.path.removeprefix(REPOSITORY_PATH)
        if (method, path) == ("GET", ""):
            return httpx.Response(200 if self.repository_exists else 404, json={})
        if (method, path) == ("POST", "/milestones"):
            self.next_milestone_number += 1
            return httpx.Response(201, json={"number": self.next_milestone_number - 1})
        if (method, path) in {("POST", "/issues"), ("POST", "/pulls")}:
            if path == "/pulls":
                self.refs_when_pull_request_opened = read_refs(self.remote)
            self.next_issue_number += 1
            return httpx.Response(201, json={"number": self.next_issue_number - 1})
        if method == "GET" and path.startswith("/pulls/"):
            # GitHub's rule: a pull request is merged once its branch is part of the base branch.
            check = run_in_remote(
                self.remote, "merge-base", "--is-ancestor", PULL_REQUEST_BRANCH, "main"
            )
            return httpx.Response(200, json={"merged": check.returncode == 0})
        return httpx.Response(201 if method == "POST" else 200, json={})

    def list_requests(self) -> list[tuple[str, str]]:
        return [(method, path) for method, path, _ in self.requests]

    def find_body(self, method: str, path: str) -> object:
        return next(
            body
            for sent_method, sent_path, body in self.requests
            if (sent_method, sent_path) == (method, path)
        )


@pytest.fixture
def fake_github(tmp_path: Path) -> FakeGitHub:
    remote = tmp_path / "tiny-service.git"
    subprocess.run(
        ["git", "init", "--bare", "--quiet", str(remote)], env=build_git_environment(), check=True
    )
    return FakeGitHub(remote)


async def publish_tiny_story(fake_github: FakeGitHub) -> str:
    transport = httpx.MockTransport(fake_github.answer)
    # The fake has no rate limit, so writes need no pause.
    async with DemoGitHub("test-token", transport=transport, write_pause=0) as github:
        remote_url = fake_github.remote.as_uri()
        return await publish_story(github, read_tiny_story(), remote_url, "test-token")


async def test_publish_creates_the_github_side_in_story_order(fake_github: FakeGitHub) -> None:
    summary = await publish_tiny_story(fake_github)

    assert fake_github.list_requests() == [
        ("GET", REPOSITORY_PATH),
        ("POST", "/orgs/technova-demo/repos"),
        ("PUT", f"{REPOSITORY_PATH}/topics"),
        ("POST", f"{REPOSITORY_PATH}/milestones"),
        ("POST", f"{REPOSITORY_PATH}/issues"),
        ("POST", f"{REPOSITORY_PATH}/pulls"),
        ("PATCH", f"{REPOSITORY_PATH}/issues/2"),
        ("PATCH", f"{REPOSITORY_PATH}/issues/1"),
        ("PATCH", f"{REPOSITORY_PATH}/milestones/1"),
        ("POST", f"{REPOSITORY_PATH}/releases"),
        ("GET", f"{REPOSITORY_PATH}/pulls/2"),
    ]
    assert summary == (
        "technova-demo/tiny-service: published; commits 3, issues 1, milestones 1, releases 1,"
        " pull requests merged 1 of 1"
    )


async def test_requests_carry_the_story_details(fake_github: FakeGitHub) -> None:
    await publish_tiny_story(fake_github)

    assert fake_github.find_body("POST", "/orgs/technova-demo/repos") == {
        "name": "tiny-service",
        "description": "A tiny repository for the demo story tests",
        "private": False,
    }
    assert fake_github.find_body("PUT", f"{REPOSITORY_PATH}/topics") == {"names": ["demo"]}
    assert fake_github.find_body("POST", f"{REPOSITORY_PATH}/milestones") == {
        "title": "v1",
        "description": "The greeting",
        "due_on": "2026-01-31T12:00:00Z",
    }
    assert fake_github.find_body("POST", f"{REPOSITORY_PATH}/issues") == {
        "title": "Add a greeting",
        "body": "Visitors should be greeted.",
        "labels": ["enhancement"],
        "milestone": 1,
    }
    assert fake_github.find_body("POST", f"{REPOSITORY_PATH}/pulls") == {
        "title": "Add a greeting",
        "body": "Closes #1.",
        "head": "add-greeting",
        "base": "main",
    }
    assert fake_github.find_body("PATCH", f"{REPOSITORY_PATH}/issues/2") == {"milestone": 1}
    assert fake_github.find_body("PATCH", f"{REPOSITORY_PATH}/issues/1") == {
        "state": "closed",
        "state_reason": "completed",
    }
    assert fake_github.find_body("PATCH", f"{REPOSITORY_PATH}/milestones/1") == {"state": "closed"}
    assert fake_github.find_body("POST", f"{REPOSITORY_PATH}/releases") == {
        "tag_name": "v1.0.0",
        "name": "v1.0.0",
        "body": "The first release, with the greeting from #2.",
    }


async def test_merge_reaches_main_only_after_the_pull_request_is_open(
    fake_github: FakeGitHub,
) -> None:
    await publish_tiny_story(fake_github)

    before = fake_github.refs_when_pull_request_opened
    after = read_refs(fake_github.remote)
    merge_sha = after["refs/heads/main"]
    parents = run_in_remote(fake_github.remote, "rev-list", "--parents", "-n", "1", merge_sha)
    assert set(before) == {"refs/heads/main", "refs/heads/add-greeting"}
    assert parents.stdout.split() == [
        merge_sha,
        before["refs/heads/main"],
        before["refs/heads/add-greeting"],
    ]
    assert after["refs/tags/v1.0.0"] == merge_sha


async def test_existing_repository_stops_the_publish_before_anything_is_created(
    fake_github: FakeGitHub,
) -> None:
    fake_github.repository_exists = True

    with pytest.raises(PublishFailed, match="technova-demo/tiny-service exists already"):
        await publish_tiny_story(fake_github)

    assert fake_github.list_requests() == [("GET", REPOSITORY_PATH)]
    assert read_refs(fake_github.remote) == {}


async def test_unplanned_issue_number_stops_the_publish_before_any_push(
    fake_github: FakeGitHub,
) -> None:
    # As if someone had opened an issue in the new repository first.
    fake_github.next_issue_number = 2

    with pytest.raises(PublishFailed) as failure:
        await publish_tiny_story(fake_github)

    assert str(failure.value) == (
        "GitHub numbered #1 of the story #2; delete technova-demo/tiny-service on GitHub,"
        " then run the script again"
    )
    assert ("POST", f"{REPOSITORY_PATH}/pulls") not in fake_github.list_requests()
    assert read_refs(fake_github.remote) == {}


def test_story_that_breaks_a_rule_is_refused_before_any_request(tmp_path: Path) -> None:
    story_folder = tmp_path / "tiny-service"
    shutil.copytree(TINY_STORY, story_folder)
    commit_file = story_folder / "commits" / "02-add-greeting" / "commit.toml"
    commit_file.write_text(commit_file.read_text().replace("2026-01-06", "2026-01-04"))

    with pytest.raises(StoryInvalid, match=r"^tiny-service: 02-add-greeting: must be dated after"):
        read_stories([story_folder])
