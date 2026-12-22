import hashlib
import secrets
from datetime import timedelta

from redis import Redis

from app.config import Settings
from app.schemas import Tokens
from app.tokens import create_access_token


class RefreshTokenUnknown(Exception):
    pass


def issue_tokens(redis: Redis, settings: Settings, user_id: int) -> Tokens:
    refresh_token = secrets.token_urlsafe(32)
    redis.set(redis_key(refresh_token), user_id, ex=timedelta(days=settings.refresh_token_days))
    return Tokens(access_token=create_access_token(user_id, settings), refresh_token=refresh_token)


def rotate(redis: Redis, settings: Settings, refresh_token: str) -> Tokens:
    # GETDEL reads and deletes in one step, so a refresh token works once, even when two
    # requests send it at the same moment.
    user_id = redis.getdel(redis_key(refresh_token))
    if user_id is None:
        raise RefreshTokenUnknown()
    return issue_tokens(redis, settings, int(user_id))


def revoke(redis: Redis, refresh_token: str) -> None:
    redis.delete(redis_key(refresh_token))


def redis_key(refresh_token: str) -> str:
    # Only a hash of the token is kept, so a copy of the Redis data cannot be used to log in.
    return "refresh-token:" + hashlib.sha256(refresh_token.encode()).hexdigest()
