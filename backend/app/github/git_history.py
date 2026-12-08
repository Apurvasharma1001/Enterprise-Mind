"""Read the author, date and changed paths of each commit in a clone (FR-14, FR-15)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.github.cloner import run_git

# %x1e and %x1f print the ASCII record and unit separators, which no SHA, timestamp or real
# name or email address contains, so commits and their fields can be split apart on them.
LOG_FORMAT = "--format=%x1e%H%x1f%an%x1f%ae%x1f%at"


@dataclass(frozen=True)
class Commit:
    sha: str
    author_name: str
    author_email: str
    authored_at: datetime
    # A merge commit lists no paths; its changes are listed under the commits it merged.
    paths: list[str]


async def read_history(clone_path: Path) -> list[Commit]:
    """List the commits of the checked-out branch, newest first, with the paths each changed."""
    # --name-only compares folder listings, which a blobless clone holds for every commit.
    # Rename detection would compare file contents and download them, so --no-renames lists a
    # renamed file as its old path and its new path instead.
    log_output = await run_git(
        "log", "--no-renames", "--name-only", "-z", LOG_FORMAT, cwd=clone_path
    )
    return parse_history(log_output)


def parse_history(log_output: str) -> list[Commit]:
    """Split git log output into commits; see LOG_FORMAT for the fields of each one."""
    # With -z, git ends each commit's fields with a NUL character, then writes a newline and
    # each changed path followed by a NUL. Paths are not quoted, so spaces come through as is.
    commits = []
    for record in log_output.split("\x1e")[1:]:
        fields, _, path_list = record.partition("\0")
        sha, author_name, author_email, authored_timestamp = fields.split("\x1f")
        # %at is a Unix timestamp, which reads the same for every commit, even one written
        # with a broken time zone.
        authored_at = datetime.fromtimestamp(int(authored_timestamp), UTC)
        paths = path_list.removeprefix("\n").split("\0")[:-1]
        commits.append(Commit(sha, author_name, author_email, authored_at, paths))
    return commits
