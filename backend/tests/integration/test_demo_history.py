import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from app.github.cloner import GitCommandFailed, build_git_environment, run_git
from scripts.demo_history import TOKEN_CREDENTIAL_HELPER, BuiltHistory, build_history, push
from scripts.demo_story import read_story
from scripts.publish_demo_repos import read_stories
from tests.demo_stories import DEMO_STORIES, TINY_STORY, TINY_STORY_PEOPLE, read_tiny_story

pytestmark = pytest.mark.anyio


async def build_tiny_history(tmp_path: Path) -> BuiltHistory:
    return await build_history(read_tiny_story(), tmp_path / "tiny-service")


async def test_commits_carry_the_story_authors_dates_and_messages(tmp_path: Path) -> None:
    history = await build_tiny_history(tmp_path)

    log = await run_git("log", "--format=%an|%ae|%aI|%cn|%cI|%s", cwd=history.path)

    merge_date = "2026-01-07T09:15:00+05:30"
    greeting_date = "2026-01-06T11:30:00+05:30"
    start_date = "2026-01-05T10:00:00+05:30"
    assert [line.split("|") for line in log.splitlines()] == [
        [
            "Rohan Das",
            "rohan.das@technova.test",
            merge_date,
            "Rohan Das",
            merge_date,
            "Merge pull request #2 from technova-demo/add-greeting",
        ],
        [
            "Aditi Rao",
            "aditi.rao@technova.test",
            greeting_date,
            "Aditi Rao",
            greeting_date,
            "Add a greeting",
        ],
        [
            "Rohan Das",
            "rohan.das@technova.test",
            start_date,
            "Rohan Das",
            start_date,
            "Start the tiny service",
        ],
    ]


async def test_merge_joins_the_branch_into_main_and_carries_the_tag(tmp_path: Path) -> None:
    history = await build_tiny_history(tmp_path)
    merge_sha = history.merge_shas["add-greeting"]

    revisions = await run_git(
        "rev-parse", "main", "v1.0.0", f"{merge_sha}^2", "add-greeting", cwd=history.path
    )
    files = await run_git("ls-tree", "-r", "--name-only", "main", cwd=history.path)

    main_sha, tag_sha, merged_parent_sha, branch_sha = revisions.split()
    assert main_sha == tag_sha == merge_sha
    assert merged_parent_sha == branch_sha
    assert files.split() == ["README.md", "greeting.txt"]


async def test_failed_git_command_names_the_commit_folder(tmp_path: Path) -> None:
    story = read_tiny_story()
    missing_deletion = replace(story.commits[1], deleted=["missing.txt"])
    story = replace(story, commits=[story.commits[0], missing_deletion, story.commits[2]])

    with pytest.raises(GitCommandFailed, match=r"^02-add-greeting: git rm failed"):
        await build_history(story, tmp_path / "tiny-service")


async def test_file_that_the_story_gitignore_matches_is_refused(tmp_path: Path) -> None:
    story_folder = tmp_path / "story" / "tiny-service"
    shutil.copytree(TINY_STORY, story_folder)
    first_commit = story_folder / "commits" / "01-start"
    (first_commit / ".gitignore").write_text("*.log\n")
    (first_commit / "debug.log").write_text("started\n")
    story = read_story(story_folder, TINY_STORY_PEOPLE)

    with pytest.raises(GitCommandFailed, match=r"^01-start: git add failed") as failure:
        await build_history(story, tmp_path / "tiny-service")

    assert "debug.log" in str(failure.value)


async def test_every_demo_story_builds_with_all_its_commits(tmp_path: Path) -> None:
    story_folders = sorted(path for path in DEMO_STORIES.iterdir() if path.is_dir())

    for story in read_stories(story_folders):
        history = await build_history(story, tmp_path / story.repository.name)

        commit_count = await run_git("rev-list", "--count", "main", cwd=history.path)
        assert int(commit_count) == len(story.commits)


async def test_this_repository_ignores_no_file_of_the_demo_stories() -> None:
    # This repository's .gitignore, and any .gitignore inside a story, would keep a story file out
    # of this repository's commits, so a clone of this repository would lack it.
    ignored = await run_git(
        "ls-files", "--others", "--ignored", "--exclude-standard", cwd=DEMO_STORIES
    )

    assert ignored == ""


async def test_push_sends_only_the_given_refs(tmp_path: Path) -> None:
    history = await build_tiny_history(tmp_path)
    remote = tmp_path / "remote.git"
    await run_git("init", "--bare", "--quiet", str(remote))

    await push(
        history.path,
        remote.as_uri(),
        ["main:refs/heads/main", "refs/tags/*:refs/tags/*"],
        "test-token",
    )

    merge_sha = history.merge_shas["add-greeting"]
    remote_refs = await run_git("show-ref", cwd=remote)
    assert remote_refs.splitlines() == [
        f"{merge_sha} refs/heads/main",
        f"{merge_sha} refs/tags/v1.0.0",
    ]


def test_credential_helper_answers_with_the_token_from_the_environment() -> None:
    answer = subprocess.run(
        ["git", "-c", f"credential.helper={TOKEN_CREDENTIAL_HELPER}", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        env=build_git_environment() | {"DEMO_GITHUB_TOKEN": "test-token"},
        capture_output=True,
        text=True,
        check=True,
    )

    assert "username=x-access-token\npassword=test-token\n" in answer.stdout
