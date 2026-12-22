import hashlib
import secrets
from datetime import timedelta

from redis import Redis

from app.config import Settings
from app.schemas import Tokens
from app.tokens import create_access_token


def issue_tokens(redis: Redis, settings: Settings, user_id: int) -> Tokens:
    refresh_token = secrets.token_urlsafe(32)
    redis.set(redis_key(refresh_token), user_id, ex=timedelta(days=settings.refresh_token_days))
    return Tokens(access_token=create_access_token(user_id, settings), refresh_token=refresh_token)


def redis_key(refresh_token: str) -> str:
    # Only a hash of the token is kept, so a copy of the Redis data cannot be used to log in.
    return "refresh-token:" + hashlib.sha256(refresh_token.encode()).hexdigest()
