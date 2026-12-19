from typing import Annotated

from pydantic import BaseModel, StringConstraints

Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=320, pattern=r"^[^@\s]+@[^@\s]+$"
    ),
]


class SignUpRequest(BaseModel):
    email: Email
    password: Annotated[str, StringConstraints(min_length=10, max_length=200)]


class UserRead(BaseModel):
    id: int
    email: str


class LoginRequest(BaseModel):
    email: Email
    password: Annotated[str, StringConstraints(max_length=200)]


class Tokens(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str
