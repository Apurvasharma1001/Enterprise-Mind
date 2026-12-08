from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.github.cloner import clone_repository, read_head_sha, run_git
from app.github.git_history import read_history
from tests.git_repositories import (
    clone_url,
    commit_all,
    create_repository,
    list_missing_objects,
    write_file,
)

pytestmark = pytest.mark.anyio


async def test_history_lists_each_commit_with_its_author_date_and_changed_paths(
    tmp_path: Path,
) -> None:
    repository = await create_repository(tmp_path / "repository")
    (repository / "README.md").write_text("# Demo\n")
    write_file(repository / "data" / "sales.csv", "month,total\n")
    await commit_all(repository, "first commit")
    first_sha = await read_head_sha(repository)
    (repository / "data" / "sales.csv").unlink()
    (repository / "monthly report.md").write_text("Sales went up.\n")
    await commit_all(
        repository,
        "second commit",
        "--author=Second Author <second@example.com>",
        "--date=2026-01-02T03:04:05+05:30",
    )
    second_sha = await read_head_sha(repository)

    history = await read_history(repository)

    assert [
        (commit.sha, commit.author_name, commit.author_email, commit.paths) for commit in history
    ] == [
        (
            second_sha,
            "Second Author",
            "second@example.com",
            ["data/sales.csv", "monthly report.md"],
        ),
        (first_sha, "Test Author", "author@example.com", ["README.md", "data/sales.csv"]),
    ]
    assert history[0].authored_at == datetime(2026, 1, 1, 21, 34, 5, tzinfo=UTC)


async def test_merge_commit_lists_no_paths_of_its_own(tmp_path: Path) -> None:
    repository = await create_repository(tmp_path / "repository")
    (repository / "README.md").write_text("# Demo\n")
    await commit_all(repository, "first commit")
    await run_git("switch", "--create", "side", cwd=repository)
    (repository / "side.txt").write_text("Written on a branch.\n")
    await commit_all(repository, "side commit")
    side_sha = await read_head_sha(repository)
    await run_git("switch", "main", cwd=repository)
    await run_git("merge", "--no-ff", "--no-edit", "side", cwd=repository)

    history = await read_history(repository)

    assert history[0].paths == []
    assert [commit.paths for commit in history if commit.sha == side_sha] == [["side.txt"]]


async def test_history_of_a_blobless_clone_downloads_no_file_contents(tmp_path: Path) -> None:
    source = await create_repository(tmp_path / "source")
    (source / "notes.txt").write_text("first line\nsecond line\nthird line\n")
    await commit_all(source, "add the notes")
    (source / "notes.txt").unlink()
    (source / "meeting notes.txt").write_text("first line\nsecond line\nthird line, edited\n")
    await commit_all(source, "rename and edit the notes")
    clone_path = tmp_path / "clone"
    await clone_repository(clone_url(source), clone_path)
    missing_before = await list_missing_objects(clone_path)

    history = await read_history(clone_path)

    # Rename detection would have downloaded the old notes to compare them with the new ones.
    assert history[0].paths == ["meeting notes.txt", "notes.txt"]
    assert missing_before
    assert await list_missing_objects(clone_path) == missing_before
