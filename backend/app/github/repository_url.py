"""Read the owner and name of a GitHub repository from the address a member pastes."""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

GITHUB_HOST = "github.com"
# GitHub's rule for user and organization names: letters, digits and single hyphens, with no
# hyphen at the start or end. Anchored because Pydantic looks for the pattern anywhere in a value.
GITHUB_LOGIN_PATTERN = r"^[A-Za-z0-9]+(-[A-Za-z0-9]+)*$"
# GitHub turns every other character in a new repository's name into a hyphen.
REPOSITORY_NAME_PATTERN = r"^[A-Za-z0-9._-]+$"
EXPECTED_FORMAT = "Use the repository's GitHub address, such as https://github.com/owner/name"


class InvalidRepositoryUrl(ValueError):
    """The text is not the address of a repository on github.com.

    It is a ValueError, so a Pydantic validator that raises it gives the request a 422.
    """


@dataclass(frozen=True)
class RepositoryReference:
    owner: str
    name: str

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.name}"


def parse_repository_url(url: str) -> RepositoryReference:
    """Read the owner and name from an address such as https://github.com/owner/name.git."""
    parts = urlsplit(url.strip())
    # Comparing the whole netloc also refuses an address with a user name, a password or a port.
    is_github_address = parts.scheme == "https" and parts.netloc.lower() == GITHUB_HOST
    if not is_github_address or parts.query or parts.fragment:
        raise InvalidRepositoryUrl(EXPECTED_FORMAT)
    segments = parts.path.strip("/").removesuffix(".git").split("/")
    if len(segments) != 2:
        raise InvalidRepositoryUrl(EXPECTED_FORMAT)
    owner, name = segments
    if not re.fullmatch(GITHUB_LOGIN_PATTERN, owner) or not is_repository_name(name):
        raise InvalidRepositoryUrl(EXPECTED_FORMAT)
    return RepositoryReference(owner=owner, name=name)


def is_repository_name(name: str) -> bool:
    # "." and ".." fit the pattern, but in an API path they mean "this folder" and "the parent".
    return re.fullmatch(REPOSITORY_NAME_PATTERN, name) is not None and name not in {".", ".."}


def build_clone_url(repository: RepositoryReference) -> str:
    """Build the address git clones from, out of the checked owner and name only."""
    return f"https://{GITHUB_HOST}/{repository.full_name}.git"
