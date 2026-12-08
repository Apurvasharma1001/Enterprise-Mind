"""Pydantic field types shared by API requests and the hierarchy seed file."""

from typing import Annotated

from pydantic import StringConstraints

from app.db.models.base import NAME_MAX_LENGTH
from app.db.models.user import EMAIL_MAX_LENGTH, GITHUB_USERNAME_MAX_LENGTH
from app.github.repository_url import GITHUB_LOGIN_PATTERN

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=NAME_MAX_LENGTH)
]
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
