"""Clone and update repositories with git and list the paths each update changed (FR-10, FR-19)."""

import asyncio
import os
from dataclasses import dataclass
from pathlib import Path

# Long enough for a repository at the 300 MB size cap (FR-11) on a slow connection.
GIT_TIMEOUT_SECONDS = 600


class GitCommandFailed(Exception):
    """A git command exited with an error or ran longer than GIT_TIMEOUT_SECONDS."""


@dataclass(frozen=True)
class ChangedPaths:
    old_head_sha: str
    new_head_sha: str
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


async def update_repository(clone_path: Path) -> ChangedPaths:
    """Move a clone to the newest commit of its branch and list the paths that changed."""
    old_head_sha = await read_head_sha(clone_path)
    await run_git("fetch", "--no-tags", "origin", cwd=clone_path)
    # The clone is only read, never edited, so it simply follows the remote branch, even after
    # a force push.
    await run_git("reset", "--hard", "@{upstream}", cwd=clone_path)
    new_head_sha = await read_head_sha(clone_path)
    # Finding renames would compare file contents, which a blobless clone first has to download.
    # Without it, a rename is listed as a deleted path and a changed one.
    diff_output = await run_git(
        "diff", "--name-status", "--no-renames", "-z", old_head_sha, new_head_sha, cwd=clone_path
    )
    changed, deleted = split_name_status(diff_output)
    return ChangedPaths(old_head_sha, new_head_sha, changed, deleted)


def split_name_status(diff_output: str) -> tuple[list[str], list[str]]:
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
    return changed, deleted


async def read_head_sha(clone_path: Path) -> str:
    return (await run_git("rev-parse", "HEAD", cwd=clone_path)).strip()


async def run_git(*arguments: str, cwd: Path | None = None) -> str:
    """Run git without this machine's git settings and return what it printed."""
    process = await asyncio.create_subprocess_exec(
        "git",
        *arguments,
        cwd=cwd,
        env=build_git_environment(),
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        async with asyncio.timeout(GIT_TIMEOUT_SECONDS):
            stdout, stderr = await process.communicate()
    except TimeoutError:
        process.kill()
        await process.wait()
        raise GitCommandFailed(
            f"git {arguments[0]} ran longer than {GIT_TIMEOUT_SECONDS} seconds"
        ) from None
    if process.returncode != 0:
        message = stderr.decode(errors="replace").strip()
        raise GitCommandFailed(f"git {arguments[0]} failed: {message}")
    # Paths are bytes to git. fsdecode keeps bytes that are not UTF-8, so a path still opens.
    return os.fsdecode(stdout)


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
