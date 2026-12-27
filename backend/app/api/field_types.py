"""Pydantic field types shared by API requests and the hierarchy seed file."""

from typing import Annotated

from pydantic import Field, StringConstraints

from app.db.models.base import NAME_MAX_LENGTH
from app.db.models.project import DESCRIPTION_MAX_LENGTH
from app.db.models.user import EMAIL_MAX_LENGTH, GITHUB_USERNAME_MAX_LENGTH
from app.github.repository_url import GITHUB_LOGIN_PATTERN

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=NAME_MAX_LENGTH)
]
# A missing description is null, so an empty one is refused rather than stored as a second kind
# of "none".
Description = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=DESCRIPTION_MAX_LENGTH)
]
Percentage = Annotated[int, Field(ge=0, le=100)]
# PostgreSQL holds ids as integers of 32 bits. A larger number names nothing, and a query with it
# would fail.
MAX_ID = 2**31 - 1
Id = Annotated[int, Field(ge=1, le=MAX_ID)]
# Lower case, as the users table stores it. The pattern only rejects values that are plainly
# not addresses; it does not try to validate every rule of the email format.
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=EMAIL_MAX_LENGTH,
        pattern=r"^[^@\s]+@[^@\s]+$",
    ),
]
# Enough for a work address, a personal one and a few old ones; a longer list is more likely a
# mistake, or an attempt to claim many addresses.
MAX_COMMIT_EMAILS = 10
CommitEmails = Annotated[list[Email], Field(max_length=MAX_COMMIT_EMAILS)]
# The same rule as a repository owner's name. Pydantic checks the pattern before lowering the
# case, so the pattern accepts capitals.
GitHubUsername = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=GITHUB_USERNAME_MAX_LENGTH,
        pattern=GITHUB_LOGIN_PATTERN,
    ),
]
