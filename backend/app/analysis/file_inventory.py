"""List a clone's files with their language, size and last commit (FR-11, FR-14)."""

import asyncio
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath

from app.analysis.languages import detect_language
from app.github.cloner import run_git
from app.github.git_history import Commit

# Installed packages, virtual environments and build output, which the authors did not write.
SKIPPED_FOLDERS = frozenset(
    {"node_modules", "venv", ".venv", "dist", "build", "__pycache__", "vendor", "target"}
)
MINIFIED_SUFFIXES = (".min.js", ".min.css")
# Folders that hold tests or the made-up files they read: test and tests in most languages,
# testdata in Go, fixtures in pytest, Ruby and JavaScript, and __tests__ and __fixtures__ in Jest.
TEST_FOLDERS = frozenset({"test", "tests", "testdata", "fixtures", "__tests__", "__fixtures__"})
# pytest collects tests from files named like the first two, and conftest.py holds its fixtures.
TEST_FILE_PATTERNS = ("test_*.py", "*_test.py", "conftest.py")
MAX_FILE_SIZE_BYTES = 1024 * 1024
# git calls a file binary when its first 8,000 bytes hold a NUL byte; the inventory agrees.
BINARY_CHECK_BYTES = 8000
# Other modes are not files of this repository: 120000 is a symbolic link, which the clone
# holds as a small file naming its target (D-34), and 160000 is a submodule, which points to a
# commit in another repository.
REGULAR_FILE_MODES = frozenset({"100644", "100755"})
# The marks that GitHub's language statistics read from .gitattributes (FR-11, D-48). A file is
# marked by the bare name or by "=true", and git's attribute pathspecs match each form on its own.
MARKED_VENDORED_OR_GENERATED = (
    ":(attr:linguist-vendored)",
    ":(attr:linguist-vendored=true)",
    ":(attr:linguist-generated)",
    ":(attr:linguist-generated=true)",
)


@dataclass(frozen=True)
class InventoryFile:
    path: str
    language: str | None
    size_bytes: int
    # None only for a file that a merge commit added by itself, as merges list no paths.
    last_commit_sha: str | None
    last_author_email: str | None


async def list_tracked_files(clone_path: Path) -> list[str]:
    """List the regular files that git tracks in the clone, outside vendored and built paths."""
    stage_listing = await run_git("ls-files", "--stage", "-z", cwd=clone_path)
    marked_paths = await list_paths_marked_vendored_or_generated(clone_path)
    return [
        path
        for path in list_regular_files(stage_listing)
        if not is_vendored_or_generated(path) and path not in marked_paths
    ]


async def list_paths_marked_vendored_or_generated(clone_path: Path) -> set[str]:
    """Return the tracked paths that .gitattributes marks as vendored or generated."""
    # git applies the patterns itself, by the rules of every attribute, so a later line such as
    # "third_party/ours/** -linguist-vendored" can take a mark off again.
    listing = await run_git("ls-files", "-z", "--", *MARKED_VENDORED_OR_GENERATED, cwd=clone_path)
    return set(listing.split("\0")[:-1])


async def build_file_inventory(
    clone_path: Path, tracked_paths: list[str], history: list[Commit]
) -> list[InventoryFile]:
    """Keep the text files among the tracked paths, with their language and last commit."""
    # Opening thousands of files blocks, so a thread does it and the event loop stays free.
    size_of_path = await asyncio.to_thread(measure_text_files, clone_path, tracked_paths)
    last_commit_of_path = find_last_commits(history)
    return [
        build_inventory_file(path, size_bytes, last_commit_of_path.get(path))
        for path, size_bytes in size_of_path.items()
    ]


def list_regular_files(stage_listing: str) -> list[str]:
    """Return the paths of the regular files in `git ls-files --stage -z` output."""
    # Each entry is "<mode> <object> <stage>", a tab and the path, ending in a NUL character.
    paths = []
    for entry in stage_listing.split("\0")[:-1]:
        details, path = entry.split("\t", 1)
        if details.split(" ", 1)[0] in REGULAR_FILE_MODES:
            paths.append(path)
    return paths


def is_vendored_or_generated(path: str) -> bool:
    """Tell whether a path is minified or inside installed packages or build output."""
    folders = path.split("/")[:-1]
    return path.endswith(MINIFIED_SUFFIXES) or any(folder in SKIPPED_FOLDERS for folder in folders)


def is_test_path(path: str) -> bool:
    """Tell whether a path belongs to the tests: a test or fixture folder, or a pytest file."""
    lowercase_path = PurePosixPath(path.lower())
    in_test_folder = not TEST_FOLDERS.isdisjoint(lowercase_path.parent.parts)
    return in_test_folder or any(
        fnmatchcase(lowercase_path.name, pattern) for pattern in TEST_FILE_PATTERNS
    )


def measure_text_files(clone_path: Path, paths: list[str]) -> dict[str, int]:
    """Return the size of each path that is a text file of at most MAX_FILE_SIZE_BYTES."""
    size_of_path = {}
    for path in paths:
        file_path = clone_path / path
        size_bytes = file_path.stat().st_size
        if size_bytes <= MAX_FILE_SIZE_BYTES and not starts_with_binary_bytes(file_path):
            size_of_path[path] = size_bytes
    return size_of_path


def starts_with_binary_bytes(file_path: Path) -> bool:
    """Tell whether a NUL byte appears in the first BINARY_CHECK_BYTES bytes of a file."""
    with file_path.open("rb") as file:
        return b"\0" in file.read(BINARY_CHECK_BYTES)


def find_last_commits(history: list[Commit]) -> dict[str, Commit]:
    """Map each path to the newest commit that changed it."""
    # The history is newest first, so the first commit that lists a path is the last change.
    last_commit_of_path: dict[str, Commit] = {}
    for commit in history:
        for path in commit.paths:
            last_commit_of_path.setdefault(path, commit)
    return last_commit_of_path


def build_inventory_file(path: str, size_bytes: int, last_commit: Commit | None) -> InventoryFile:
    """Describe one kept file for the inventory."""
    return InventoryFile(
        path=path,
        language=detect_language(path),
        size_bytes=size_bytes,
        last_commit_sha=last_commit.sha if last_commit else None,
        last_author_email=last_commit.author_email if last_commit else None,
    )
