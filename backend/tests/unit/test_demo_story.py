import re
import shutil
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from scripts.demo_story import RepositoryStory, StoryInvalid, read_story
from scripts.demo_story_rules import find_story_problems
from scripts.publish_demo_repos import read_stories
from tests.demo_stories import DEMO_STORIES, TINY_STORY, TINY_STORY_PEOPLE, read_tiny_story


def problems_with(story: RepositoryStory, **repository_changes: object) -> list[str]:
    repository = story.repository.model_copy(update=repository_changes)
    return find_story_problems(replace(story, repository=repository))


def test_story_lists_commits_in_folder_order_with_their_authors_and_files() -> None:
    story = read_tiny_story()

    assert [
        (commit.folder.name, commit.author_name, commit.branch, commit.changed, commit.deleted)
        for commit in story.commits
    ] == [
        ("01-start", "Rohan Das", "main", ["README.md", "notes.txt"], []),
        ("02-add-greeting", "Aditi Rao", "add-greeting", ["greeting.txt"], ["notes.txt"]),
        ("03-merge-greeting", "Rohan Das", "main", [], []),
    ]
    assert story.commits[0].date == datetime(2026, 1, 5, 4, 30, tzinfo=UTC)
    assert story.commits[1].message == "Add a greeting\n\nFixes #1"
    assert (story.commits[2].merged_branch, story.commits[2].tag) == ("add-greeting", "v1.0.0")


def test_tiny_story_follows_every_rule() -> None:
    assert find_story_problems(read_tiny_story()) == []


def test_demo_stories_follow_every_rule_with_the_seed_hierarchy() -> None:
    story_folders = sorted(path for path in DEMO_STORIES.iterdir() if path.is_dir())

    stories = read_stories(story_folders)

    # The publish command is given story folders, so each folder is named after its repository.
    assert [story.repository.name for story in stories] == [folder.name for folder in story_folders]


def test_commit_by_someone_outside_the_hierarchy_is_refused() -> None:
    message = "aditi.rao@technova.test is not a commit email"
    with pytest.raises(StoryInvalid, match=re.escape(message)):
        read_story(TINY_STORY, TINY_STORY_PEOPLE[:1])


def test_misspelled_key_in_a_commit_file_is_refused(tmp_path: Path) -> None:
    story_folder = tmp_path / "tiny-service"
    shutil.copytree(TINY_STORY, story_folder)
    commit_file = story_folder / "commits" / "02-add-greeting" / "commit.toml"
    commit_file.write_text(commit_file.read_text().replace("deleted =", "delete ="))

    with pytest.raises(StoryInvalid, match="Extra inputs are not permitted"):
        read_story(story_folder, TINY_STORY_PEOPLE)


def test_commits_must_be_dated_in_folder_order() -> None:
    story = read_tiny_story()
    late_start = replace(story.commits[0], date=story.commits[1].date)

    problems = find_story_problems(replace(story, commits=[late_start, *story.commits[1:]]))

    assert problems == ["02-add-greeting: must be dated after 01-start"]


def test_commit_on_a_branch_after_its_merge_is_refused() -> None:
    story = read_tiny_story()
    late_fix = replace(
        story.commits[1],
        folder=TINY_STORY / "commits" / "04-late-fix",
        date=story.commits[2].date + timedelta(days=1),
    )

    problems = find_story_problems(replace(story, commits=[*story.commits, late_fix]))

    assert problems == ["04-late-fix: branch add-greeting was merged already"]


def test_issue_and_pull_request_numbers_must_follow_their_creation_order() -> None:
    story = read_tiny_story()
    third_issue = story.repository.issues[0].model_copy(update={"number": 3})

    problems = problems_with(story, issues=[*story.repository.issues, third_issue])

    assert problems == ["issues, then pull requests, must be numbered 1 to 3 in order"]


def test_reference_to_a_number_outside_the_story_is_refused() -> None:
    story = read_tiny_story()
    pull_request = story.repository.pull_requests[0].model_copy(update={"body": "Closes #1, #9."})

    problems = problems_with(story, pull_requests=[pull_request])

    assert problems == ["pull request #2: #9 is not an issue or pull request of the story"]


def test_closing_keyword_may_not_name_an_issue_the_story_leaves_open() -> None:
    story = read_tiny_story()
    open_issue = story.repository.issues[0].model_copy(update={"state": "open"})

    problems = problems_with(story, issues=[open_issue])

    assert problems == [
        "02-add-greeting: a closing keyword names #1, which the story leaves open",
        "pull request #2: a closing keyword names #1, which the story leaves open",
    ]


def test_python_file_that_does_not_compile_is_refused(tmp_path: Path) -> None:
    story_folder = tmp_path / "tiny-service"
    shutil.copytree(TINY_STORY, story_folder)
    (story_folder / "commits" / "01-start" / "greet.py").write_text("def greet(:\n")

    problems = find_story_problems(read_story(story_folder, TINY_STORY_PEOPLE))

    assert len(problems) == 1
    assert problems[0].startswith("01-start/greet.py: ")


def test_workflow_file_is_refused(tmp_path: Path) -> None:
    story_folder = tmp_path / "tiny-service"
    shutil.copytree(TINY_STORY, story_folder)
    workflows = story_folder / "commits" / "01-start" / ".github" / "workflows"
    workflows.mkdir(parents=True)
    (workflows / "tests.yml").write_text("on: push\n")

    problems = find_story_problems(read_story(story_folder, TINY_STORY_PEOPLE))

    assert problems == ["01-start/.github/workflows/tests.yml: workflow files cannot be published"]


@pytest.mark.parametrize("file_name", ["package.json", "eda.ipynb"])
def test_json_file_that_does_not_parse_is_refused(tmp_path: Path, file_name: str) -> None:
    story_folder = tmp_path / "tiny-service"
    shutil.copytree(TINY_STORY, story_folder)
    # A trailing comma is a common slip in hand-written JSON.
    (story_folder / "commits" / "01-start" / file_name).write_text('{"name": "tiny-service",}\n')

    problems = find_story_problems(read_story(story_folder, TINY_STORY_PEOPLE))

    assert len(problems) == 1
    assert problems[0].startswith(f"01-start/{file_name}: ")


def test_gitattributes_file_is_refused(tmp_path: Path) -> None:
    story_folder = tmp_path / "tiny-service"
    shutil.copytree(TINY_STORY, story_folder)
    data_folder = story_folder / "commits" / "01-start" / "data"
    data_folder.mkdir()
    (data_folder / ".gitattributes").write_text("*.csv -linguist-vendored\n")

    problems = find_story_problems(read_story(story_folder, TINY_STORY_PEOPLE))

    assert problems == [
        "01-start/data/.gitattributes: .gitattributes files cannot be part of a story"
    ]
