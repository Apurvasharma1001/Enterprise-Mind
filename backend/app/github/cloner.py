"""Clone, fetch and check out repositories with git, and read the files of a commit (FR-10)."""

import asyncio
import os
from dataclasses import dataclass
from pathlib import Path

# Long enough for a repository at the 300 MB size cap (FR-11) on a slow connection.
GIT_TIMEOUT_SECONDS = 600


class GitCommandFailed(Exception):
    """A git command exited with an error, found no such file or ran past GIT_TIMEOUT_SECONDS."""


@dataclass(frozen=True)
class ChangedPaths:
    changed: list[str]
    deleted: list[str]


async def clone_repository(clone_url: str, destination: Path) -> str:
    """Clone the default branch without file contents of old commits; return the head commit."""
    # --filter=blob:none downloads every commit and folder listing, but file contents only for
    # the checkout; git fetches other contents when a command needs them (D-02).
    # core.symlinks=false checks a symbolic link out as a small file holding the link's target,
    # so a link in the repository cannot lead the analyzers to files outside the clone.
    await run_git(
        "clone",
        "--filter=blob:none",
        "--single-branch",
        "--no-tags",
        "--config",
        "core.symlinks=false",
        "--",
        clone_url,
        str(destination),
    )
    return await read_head_sha(destination)


async def fetch_branch(clone_path: Path, branch: str) -> str:
    """Download the newest commits of a branch and return its head; the checkout stays as it is."""
    # Naming the branch on each fetch finds a default branch renamed on GitHub, and "+" lets the
    # local copy of the branch follow a force push. The analysis-worker checks out the commit of
    # each sync itself, so files never change while it reads them (D-42).
    remote_branch = f"refs/remotes/origin/{branch}"
    await run_git(
        "fetch", "--no-tags", "origin", f"+refs/heads/{branch}:{remote_branch}", cwd=clone_path
    )
    return await read_head_sha(clone_path, remote_branch)


async def checkout_commit(clone_path: Path, sha: str) -> None:
    """Check out a commit, downloading the file contents that the blobless clone lacks."""
    # --detach checks out the commit itself, not a branch. --force replaces files that a stopped
    # checkout left half-written; nobody edits the clone's files by hand.
    await run_git("checkout", "--force", "--detach", sha, cwd=clone_path)


async def has_commit(clone_path: Path, sha: str) -> bool:
    """Tell whether the clone holds a commit, which a force push and git's clean-up can remove."""
    try:
        await run_git("cat-file", "-e", f"{sha}^{{commit}}", cwd=clone_path)
    except GitCommandFailed:
        return False
    return True


async def list_changed_paths(clone_path: Path, old_sha: str, new_sha: str) -> ChangedPaths:
    """List the paths that changed and the paths that were deleted between two commits."""
    # Finding renames would compare file contents, which a blobless clone first has to download.
    # Without it, a rename is listed as a deleted path and a changed one.
    diff_output = await run_git(
        "diff", "--name-status", "--no-renames", "-z", old_sha, new_sha, cwd=clone_path
    )
    return split_name_status(diff_output)


def split_name_status(diff_output: str) -> ChangedPaths:
    # With -z, git ends each status letter and each path with a NUL character and does not quote
    # paths, so names with spaces or quotes come through unchanged.
    fields = diff_output.split("\0")[:-1]
    changed: list[str] = []
    deleted: list[str] = []
    for status, path in zip(fields[::2], fields[1::2], strict=True):
        if status == "D":
            deleted.append(path)
        else:
            changed.append(path)
    return ChangedPaths(changed, deleted)


async def read_files(clone_path: Path, sha: str, paths: list[str]) -> dict[str, bytes]:
    """Read files as they are in a commit, whichever commit is checked out."""
    # One git process answers for all files. With -Z it ends every name and every part of its
    # answer with a NUL character, so a path can hold any other character.
    names = "".join(f"{sha}:{path}\0" for path in paths)
    output = await run_git_with_input(
        os.fsencode(names), "cat-file", "--batch", "-Z", cwd=clone_path
    )
    content_of_path = {}
    start = 0
    for path in paths:
        header_end = output.index(b"\0", start)
        # "<object id> blob <size>", which the content follows, or "<name> missing".
        header = output[start:header_end]
        if header.endswith(b" missing"):
            raise GitCommandFailed(f"git cat-file found no {path} in commit {sha}")
        content_start = header_end + 1
        content_end = content_start + int(header.split(b" ")[2])
        content_of_path[path] = output[content_start:content_end]
        start = content_end + 1
    return content_of_path


async def read_head_sha(clone_path: Path, ref: str = "HEAD") -> str:
    """Return the commit a ref points to; HEAD is the checked-out commit."""
    return (await run_git("rev-parse", ref, cwd=clone_path)).strip()


async def run_git(
    *arguments: str, cwd: Path | None = None, environment: dict[str, str] | None = None
) -> str:
    """Run git without this machine's git settings and return what it printed.

    environment adds variables to git's environment, such as the author of a new commit.
    """
    output = await run_git_with_input(b"", *arguments, cwd=cwd, environment=environment)
    # Paths are bytes to git. fsdecode keeps bytes that are not UTF-8, so a path still opens.
    return os.fsdecode(output)


async def run_git_with_input(
    standard_input: bytes,
    *arguments: str,
    cwd: Path | None = None,
    environment: dict[str, str] | None = None,
) -> bytes:
    """Run git like run_git with something to read, and return the bytes it printed."""
    process = await asyncio.create_subprocess_exec(
        "git",
        *arguments,
        cwd=cwd,
        env=build_git_environment() | (environment or {}),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        async with asyncio.timeout(GIT_TIMEOUT_SECONDS):
            stdout, stderr = await process.communicate(standard_input)
    except TimeoutError:
        process.kill()
        await process.wait()
        raise GitCommandFailed(
            f"git {arguments[0]} ran longer than {GIT_TIMEOUT_SECONDS} seconds"
        ) from None
    if process.returncode != 0:
        message = stderr.decode(errors="replace").strip()
        raise GitCommandFailed(f"git {arguments[0]} failed: {message}")
    return stdout


def build_git_environment() -> dict[str, str]:
    # Settings of the machine could change what git does here: a credential helper could send a
    # stored password, url.*.insteadOf could change the address, and Git LFS would replace the
    # LFS pointer files that dataset detection reads (FR-13). Git variables such as GIT_DIR are
    # left out for the same reason.
    environment = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith("GIT_") and name != "SSH_ASKPASS"
    }
    environment["GIT_CONFIG_GLOBAL"] = os.devnull
    environment["GIT_CONFIG_NOSYSTEM"] = "1"
    # Fail at once instead of asking for a user name and password that nobody will type.
    environment["GIT_TERMINAL_PROMPT"] = "0"
    return environment
