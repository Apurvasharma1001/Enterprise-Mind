"""Where a fact about a repository can be checked on GitHub (FR-31, D-57)."""

from dataclasses import dataclass
from urllib.parse import quote


@dataclass(frozen=True)
class Evidence:
    """A repository, one of its files, or one line of a file."""

    repository_name: str
    # The commit that the facts were read from, or the branch until the first sync is finished.
    revision: str
    # None for what GitHub says about the whole repository, such as its languages.
    path: str | None = None
    line: int | None = None

    @property
    def url(self) -> str:
        """The address of the page on GitHub that shows the evidence."""
        repository_url = f"https://github.com/{self.repository_name}"
        if self.path is None:
            return repository_url
        file_url = f"{repository_url}/blob/{quote(f'{self.revision}/{self.path}')}"
        # GitHub shows a README or a notebook as a page without lines; plain=1 asks for its text.
        return file_url if self.line is None else f"{file_url}?plain=1#L{self.line}"
