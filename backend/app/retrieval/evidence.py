"""Where a fact can be checked: on GitHub, or on the project's page here (FR-31, D-57, D-61)."""

from dataclasses import dataclass
from pathlib import PurePosixPath
from urllib.parse import quote


@dataclass(frozen=True)
class Evidence:
    """A repository, one of its files, or lines of a file."""

    repository_name: str
    # The commit that the facts were read from, or the branch until the first sync is finished.
    revision: str
    # None for what GitHub says about the whole repository, such as its languages.
    path: str | None = None
    line: int | None = None
    # Only for a piece of a file, which has several lines.
    end_line: int | None = None

    @property
    def place(self) -> str:
        """Name the file and its lines, such as "README.md line 31"."""
        if self.path is None:
            return "GitHub's language statistics"
        if self.line is None:
            return self.path
        if self.end_line is None:
            return f"{self.path} line {self.line}"
        return f"{self.path} lines {self.line} to {self.end_line}"

    @property
    def url(self) -> str:
        """The address of the page on GitHub that shows the evidence."""
        if self.path is None:
            return link_repository(self.repository_name)
        file_url = link_repository(self.repository_name, f"blob/{self.revision}/{self.path}")
        if self.line is None:
            return file_url
        lines = f"L{self.line}" if self.end_line is None else f"L{self.line}-L{self.end_line}"
        # GitHub shows a README or a notebook as a page without lines; plain=1 asks for its text.
        return f"{file_url}?plain=1#{lines}"

    @property
    def folder_url(self) -> str:
        """The address of the page on GitHub that lists the folder of the file."""
        folder = PurePosixPath(self.revision, self.path or "").parent
        return link_repository(self.repository_name, f"tree/{folder}")


def link_repository(repository_name: str, page: str = "") -> str:
    """Give the address of a repository on GitHub, or of one of its pages, such as "issues"."""
    return f"https://github.com/{repository_name}/{quote(page)}".rstrip("/")


def link_project(project_id: int) -> str:
    """Give the path of a project's page, for what its people declare and what code adds up."""
    return f"/projects/{project_id}"
