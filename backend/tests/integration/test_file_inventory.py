from pathlib import Path

import pytest

from app.analysis.file_inventory import (
    MAX_FILE_SIZE_BYTES,
    InventoryFile,
    build_file_inventory,
    list_tracked_files,
)
from app.github.cloner import clone_repository, read_head_sha, run_git
from app.github.git_history import read_history
from tests.git_repositories import clone_url, commit_all, create_repository, write_file

pytestmark = pytest.mark.anyio


async def build_inventory_of_clone(source: Path, clone_path: Path) -> list[InventoryFile]:
    await clone_repository(clone_url(source), clone_path)
    tracked_paths = await list_tracked_files(clone_path)
    return await build_file_inventory(clone_path, tracked_paths, await read_history(clone_path))


async def commit_files_to_leave_out(source: Path) -> None:
    (source / "README.md").write_text("# Demo\n")
    write_file(source / "node_modules" / "left-pad" / "index.js", "module.exports = 1;\n")
    write_file(source / "static" / "app.min.js", "var a=1;\n")
    (source / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
    (source / "export.csv").write_text("x" * (MAX_FILE_SIZE_BYTES + 1))
    (source / "latest").symlink_to("README.md")
    await run_git("add", "--all", cwd=source)
    # A submodule is stored as a gitlink: an index entry pointing to a commit of another
    # repository. One can be added without that repository existing.
    gitlink = f"160000,{'1' * 40},libs/shared"
    await run_git("update-index", "--add", "--cacheinfo", gitlink, cwd=source)
    await run_git("commit", "--message", "first commit", cwd=source)


async def test_inventory_records_language_size_and_last_commit_of_each_file(
    tmp_path: Path,
) -> None:
    source = await create_repository(tmp_path / "source")
    (source / "README.md").write_text("# Demo\n")
    write_file(source / "app" / "main.py", "print('hello')\n")
    await commit_all(source, "first commit")
    first_sha = await read_head_sha(source)
    (source / "README.md").write_text("# Demo, second version\n")
    await commit_all(source, "second commit", "--author=Second Author <second@example.com>")
    second_sha = await read_head_sha(source)

    inventory = await build_inventory_of_clone(source, tmp_path / "clone")

    assert inventory == [
        InventoryFile("README.md", "Markdown", 23, second_sha, "second@example.com"),
        InventoryFile("app/main.py", "Python", 15, first_sha, "author@example.com"),
    ]


async def test_tracked_files_leave_out_links_submodules_and_vendored_paths(
    tmp_path: Path,
) -> None:
    source = await create_repository(tmp_path / "source")
    await commit_files_to_leave_out(source)
    clone_path = tmp_path / "clone"
    await clone_repository(clone_url(source), clone_path)

    assert await list_tracked_files(clone_path) == ["README.md", "export.csv", "logo.png"]


async def test_tracked_files_leave_out_files_that_gitattributes_marks_vendored_or_generated(
    tmp_path: Path,
) -> None:
    source = await create_repository(tmp_path / "source")
    marks = (
        "third_party/** linguist-vendored\n"
        "third_party/ours/** -linguist-vendored\n"
        "docs/api.md linguist-generated=true\n"
        "build.py linguist-generated=false\n"
    )
    write_file(source / ".gitattributes", marks)
    for path in [
        "build.py",
        "docs/api.md",
        "docs/guide.md",
        "third_party/lib.py",
        "third_party/ours/mine.py",
    ]:
        write_file(source / path, "x = 1\n")
    await commit_all(source, "first commit")
    clone_path = tmp_path / "clone"
    await clone_repository(clone_url(source), clone_path)

    assert await list_tracked_files(clone_path) == [
        ".gitattributes",
        "build.py",
        "docs/guide.md",
        "third_party/ours/mine.py",
    ]


async def test_inventory_leaves_out_binary_and_large_files(tmp_path: Path) -> None:
    source = await create_repository(tmp_path / "source")
    await commit_files_to_leave_out(source)

    inventory = await build_inventory_of_clone(source, tmp_path / "clone")

    assert [file.path for file in inventory] == ["README.md"]
