from pathlib import Path

import pytest

from app.github.cloner import (
    GitCommandFailed,
    clone_repository,
    read_head_sha,
    run_git,
    update_repository,
)

pytestmark = pytest.mark.anyio


async def commit_all(repository_path: Path, message: str) -> None:
    await run_git("add", "--all", cwd=repository_path)
    await run_git("commit", "--message", message, cwd=repository_path)


@pytest.fixture
async def source(tmp_path: Path) -> Path:
    """A repository on the local disk that stands in for one on GitHub, with one commit."""
    source_path = tmp_path / "source"
    await run_git("init", "--initial-branch=main", str(source_path))
    await run_git("config", "user.name", "Test Author", cwd=source_path)
    await run_git("config", "user.email", "author@example.com", cwd=source_path)
    # A filtered clone needs the server to allow filters; GitHub does.
    await run_git("config", "uploadpack.allowFilter", "true", cwd=source_path)
    (source_path / "README.md").write_text("# Demo\n")
    (source_path / "data").mkdir()
    (source_path / "data" / "sales.csv").write_text("month,total\n")
    await commit_all(source_path, "first commit")
    return source_path


def clone_url(source: Path) -> str:
    # A file:// address makes git talk to the source as to a server; a plain path would copy it.
    return source.as_uri()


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

    # --missing=print marks with "?" each object the history needs that is not on disk.
    objects = await run_git("rev-list", "--objects", "--all", "--missing=print", cwd=clone_path)
    missing = [line for line in objects.splitlines() if line.startswith("?")]
    assert len(missing) == 1
    assert await run_git("log", "--format=%s", cwd=clone_path) == "second commit\nfirst commit\n"


async def test_update_lists_changed_and_deleted_paths(source: Path, tmp_path: Path) -> None:
    clone_path = tmp_path / "clone"
    first_sha = await clone_repository(clone_url(source), clone_path)
    (source / "README.md").write_text("# Demo, second version\n")
    (source / "monthly report.md").write_text("Sales went up.\n")
    (source / "data" / "sales.csv").unlink()
    await commit_all(source, "second commit")

    changes = await update_repository(clone_path)

    assert changes.old_head_sha == first_sha
    assert changes.new_head_sha == await read_head_sha(source)
    assert sorted(changes.changed) == ["README.md", "monthly report.md"]
    assert changes.deleted == ["data/sales.csv"]
    assert (clone_path / "monthly report.md").read_text() == "Sales went up.\n"
    assert not (clone_path / "data" / "sales.csv").exists()


async def test_update_follows_a_rewritten_branch(source: Path, tmp_path: Path) -> None:
    clone_path = tmp_path / "clone"
    await clone_repository(clone_url(source), clone_path)
    (source / "README.md").write_text("# Demo, rewritten\n")
    await run_git("commit", "--all", "--amend", "--message", "rewritten", cwd=source)

    changes = await update_repository(clone_path)

    assert changes.new_head_sha == await read_head_sha(source)
    assert changes.changed == ["README.md"]
    assert (clone_path / "README.md").read_text() == "# Demo, rewritten\n"


async def test_symbolic_links_are_checked_out_as_plain_files(source: Path, tmp_path: Path) -> None:
    (source / "first_link").symlink_to("/etc/hostname")
    await commit_all(source, "add a link")
    clone_path = tmp_path / "clone"
    await clone_repository(clone_url(source), clone_path)
    (source / "second_link").symlink_to("../outside")
    await commit_all(source, "add another link")

    await update_repository(clone_path)

    for link_name, target in (("first_link", "/etc/hostname"), ("second_link", "../outside")):
        checked_out = clone_path / link_name
        assert not checked_out.is_symlink()
        assert checked_out.read_text() == target


async def test_clone_of_a_missing_repository_fails(tmp_path: Path) -> None:
    with pytest.raises(GitCommandFailed, match="git clone failed"):
        await clone_repository(clone_url(tmp_path / "missing"), tmp_path / "clone")
