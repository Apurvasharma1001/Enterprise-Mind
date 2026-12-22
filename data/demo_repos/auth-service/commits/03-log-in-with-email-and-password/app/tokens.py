from datetime import UTC, datetime, timedelta

import jwt

from app.config import Settings

ALGORITHM = "HS256"


class InvalidAccessToken(Exception):
    pass


def create_access_token(user_id: int, settings: Settings) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm=ALGORITHM)


def read_user_id(token: str, settings: Settings) -> int:
    try:
        # Naming the one algorithm and requiring exp refuses a token signed some other way, such
        # as with "none", and a token that never expires.
        claims = jwt.decode(
            token, settings.jwt_secret, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]}
        )
    except jwt.InvalidTokenError as error:
        raise InvalidAccessToken(str(error)) from error
    return int(claims["sub"])
