from pathlib import Path

import pytest

from app.github.cloner import (
    GitCommandFailed,
    checkout_commit,
    clone_repository,
    fetch_branch,
    has_commit,
    list_changed_paths,
    read_files,
    read_head_sha,
    run_git,
)
from tests.git_repositories import (
    clone_url,
    commit_all,
    create_repository,
    list_missing_objects,
    write_file,
)

pytestmark = pytest.mark.anyio

# A commit id that no repository in these tests holds.
UNKNOWN_SHA = "0123456789abcdef0123456789abcdef01234567"


@pytest.fixture
async def source(tmp_path: Path) -> Path:
    """A repository on the local disk that stands in for one on GitHub, with one commit."""
    source_path = await create_repository(tmp_path / "source")
    (source_path / "README.md").write_text("# Demo\n")
    write_file(source_path / "data" / "sales.csv", "month,total\n")
    await commit_all(source_path, "first commit")
    return source_path


async def test_clone_checks_out_the_files_and_returns_the_head_commit(
    source: Path, tmp_path: Path
) -> None:
    clone_path = tmp_path / "clone"

    head_sha = await clone_repository(clone_url(source), clone_path)

    assert head_sha == await read_head_sha(source)
    assert (clone_path / "data" / "sales.csv").read_text() == "month,total\n"


async def test_clone_downloads_file_contents_only_for_the_checkout(
    source: Path, tmp_path: Path
) -> None:
    (source / "README.md").write_text("# Demo, second version\n")
    await commit_all(source, "second commit")
    clone_path = tmp_path / "clone"

    await clone_repository(clone_url(source), clone_path)

    assert len(await list_missing_objects(clone_path)) == 1
    assert await run_git("log", "--format=%s", cwd=clone_path) == "second commit\nfirst commit\n"


async def test_fetch_returns_the_new_head_and_leaves_the_checked_out_files_alone(
    source: Path, tmp_path: Path
) -> None:
    clone_path = tmp_path / "clone"
    first_sha = await clone_repository(clone_url(source), clone_path)
    (source / "README.md").write_text("# Demo, second version\n")
    await commit_all(source, "second commit")

    head_sha = await fetch_branch(clone_path, "main")

    assert head_sha == await read_head_sha(source)
    assert await read_head_sha(clone_path) == first_sha
    assert (clone_path / "README.md").read_text() == "# Demo\n"


async def test_changed_paths_list_changed_and_deleted_files(source: Path, tmp_path: Path) -> None:
    clone_path = tmp_path / "clone"
    first_sha = await clone_repository(clone_url(source), clone_path)
    (source / "README.md").write_text("# Demo, second version\n")
    (source / "monthly report.md").write_text("Sales went up.\n")
    (source / "data" / "sales.csv").unlink()
    await commit_all(source, "second commit")
    head_sha = await fetch_branch(clone_path, "main")

    changes = await list_changed_paths(clone_path, first_sha, head_sha)

    assert sorted(changes.changed) == ["README.md", "monthly report.md"]
    assert changes.deleted == ["data/sales.csv"]


async def test_fetch_follows_a_rewritten_branch(source: Path, tmp_path: Path) -> None:
    clone_path = tmp_path / "clone"
    first_sha = await clone_repository(clone_url(source), clone_path)
    (source / "README.md").write_text("# Demo, rewritten\n")
    await run_git("commit", "--all", "--amend", "--message", "rewritten", cwd=source)

    head_sha = await fetch_branch(clone_path, "main")

    assert head_sha == await read_head_sha(source)
    assert (await list_changed_paths(clone_path, first_sha, head_sha)).changed == ["README.md"]


async def test_fetch_follows_a_renamed_default_branch(source: Path, tmp_path: Path) -> None:
    clone_path = tmp_path / "clone"
    await clone_repository(clone_url(source), clone_path)
    await run_git("branch", "--move", "main", "trunk", cwd=source)
    (source / "README.md").write_text("# Demo, on trunk\n")
    await commit_all(source, "first commit on trunk")

    head_sha = await fetch_branch(clone_path, "trunk")

    assert head_sha == await read_head_sha(source)


async def test_checkout_moves_the_files_to_the_commit_it_is_given(
    source: Path, tmp_path: Path
) -> None:
    clone_path = tmp_path / "clone"
    first_sha = await clone_repository(clone_url(source), clone_path)
    (source / "README.md").write_text("# Demo, second version\n")
    await commit_all(source, "second commit")
    head_sha = await fetch_branch(clone_path, "main")

    # The second commit's README was never downloaded; the checkout fetches it.
    await checkout_commit(clone_path, head_sha)

    assert await read_head_sha(clone_path) == head_sha
    assert (clone_path / "README.md").read_text() == "# Demo, second version\n"
    await checkout_commit(clone_path, first_sha)
    assert (clone_path / "README.md").read_text() == "# Demo\n"


async def test_files_are_read_as_they_are_in_a_commit_that_is_not_checked_out(
    source: Path,
) -> None:
    first_sha = await read_head_sha(source)
    (source / "README.md").write_text("# Demo, second version\n")
    (source / "data" / "sales.csv").unlink()
    await commit_all(source, "second commit")

    content_of_path = await read_files(source, first_sha, ["data/sales.csv", "README.md"])

    assert content_of_path == {"data/sales.csv": b"month,total\n", "README.md": b"# Demo\n"}


async def test_files_are_read_byte_for_byte_whatever_their_names(source: Path) -> None:
    contents = {
        "empty.py": b"",
        "monthly report.md": b"Sales\r\nwent up.",
        "two\nlines.txt": b"a\0b\n\0",
        "caf\N{LATIN SMALL LETTER E WITH ACUTE}.txt": b"\xff\xfe",
        "gone missing": b"found missing",
    }
    for path, content in contents.items():
        (source / path).write_bytes(content)
    await commit_all(source, "add files")

    assert await read_files(source, await read_head_sha(source), list(contents)) == contents


async def test_reading_a_file_that_the_commit_lacks_fails(source: Path) -> None:
    head_sha = await read_head_sha(source)

    with pytest.raises(GitCommandFailed, match=f"no setup.py in commit {head_sha}"):
        await read_files(source, head_sha, ["README.md", "setup.py"])


async def test_clone_holds_its_commits_but_not_unknown_ones(source: Path, tmp_path: Path) -> None:
    clone_path = tmp_path / "clone"

    head_sha = await clone_repository(clone_url(source), clone_path)

    assert await has_commit(clone_path, head_sha)
    assert not await has_commit(clone_path, UNKNOWN_SHA)


async def test_symbolic_links_are_checked_out_as_plain_files(source: Path, tmp_path: Path) -> None:
    (source / "link").symlink_to("/etc/hostname")
    await commit_all(source, "add a link")
    clone_path = tmp_path / "clone"

    await clone_repository(clone_url(source), clone_path)

    assert not (clone_path / "link").is_symlink()
    assert (clone_path / "link").read_text() == "/etc/hostname"
    # The setting stays in the clone, so the analysis-worker's later checkouts follow it too.
    assert await run_git("config", "core.symlinks", cwd=clone_path) == "false\n"


async def test_clone_of_a_missing_repository_fails(tmp_path: Path) -> None:
    with pytest.raises(GitCommandFailed, match="git clone failed"):
        await clone_repository(clone_url(tmp_path / "missing"), tmp_path / "clone")
