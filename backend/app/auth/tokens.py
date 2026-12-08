from datetime import UTC, datetime, timedelta

import jwt

ACCESS_TOKEN_LIFETIME = timedelta(minutes=15)
# Fixed on both sides, so a token cannot choose its own algorithm, such as "none".
ALGORITHM = "HS256"


class InvalidToken(Exception):
    """The access token is malformed, expired or not signed with this server's key."""


def create_access_token(user_id: int, secret_key: str) -> str:
    """Sign a short-lived token that carries only the user's id."""
    expires_at = datetime.now(UTC) + ACCESS_TOKEN_LIFETIME
    # RFC 7519 defines "sub" as a string.
    return jwt.encode({"sub": str(user_id), "exp": expires_at}, secret_key, algorithm=ALGORITHM)


def read_access_token(token: str, secret_key: str) -> int:
    """Return the user id from a valid access token, or raise InvalidToken."""
    try:
        claims = jwt.decode(
            token, secret_key, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]}
        )
    except jwt.InvalidTokenError as error:
        raise InvalidToken(str(error)) from error
    return int(claims["sub"])
