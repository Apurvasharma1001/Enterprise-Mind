import secrets
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.auth.tokens import InvalidToken, create_access_token, read_access_token

SECRET_KEY = secrets.token_hex(32)


def test_access_token_carries_the_user_id() -> None:
    token = create_access_token(7, SECRET_KEY)

    assert read_access_token(token, SECRET_KEY) == 7


def test_expired_token_is_rejected() -> None:
    expired_at = datetime.now(UTC) - timedelta(minutes=1)
    token = jwt.encode({"sub": "7", "exp": expired_at}, SECRET_KEY, algorithm="HS256")

    with pytest.raises(InvalidToken):
        read_access_token(token, SECRET_KEY)


def test_token_signed_with_another_key_is_rejected() -> None:
    token = create_access_token(7, secrets.token_hex(32))

    with pytest.raises(InvalidToken):
        read_access_token(token, SECRET_KEY)


def test_unsigned_token_is_rejected() -> None:
    expires_at = datetime.now(UTC) + timedelta(minutes=1)
    token = jwt.encode({"sub": "7", "exp": expires_at}, "", algorithm="none")

    with pytest.raises(InvalidToken):
        read_access_token(token, SECRET_KEY)


def test_token_without_expiry_is_rejected() -> None:
    token = jwt.encode({"sub": "7"}, SECRET_KEY, algorithm="HS256")

    with pytest.raises(InvalidToken):
        read_access_token(token, SECRET_KEY)
