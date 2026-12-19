import hashlib
import secrets
from datetime import timedelta

from redis.asyncio import Redis

REFRESH_TOKEN_LIFETIME = timedelta(days=7)
REFRESH_TOKEN_BYTES = 32
REDIS_KEY_PREFIX = "refresh_token:"


async def issue_refresh_token(redis: Redis, user_id: int) -> str:
    """Create a random refresh token for the user and store its hash until it expires."""
    refresh_token = secrets.token_urlsafe(REFRESH_TOKEN_BYTES)
    await redis.set(build_redis_key(refresh_token), user_id, ex=REFRESH_TOKEN_LIFETIME)
    return refresh_token


async def redeem_refresh_token(redis: Redis, refresh_token: str) -> int | None:
    """Use up a refresh token and return its user id, or None if it is unknown or expired."""
    # GETDEL reads and deletes in one step, so a token works only once, even when two requests
    # bring it at the same moment.
    user_id = await redis.getdel(build_redis_key(refresh_token))
    if user_id is None:
        return None
    return int(user_id)


async def revoke_refresh_token(redis: Redis, refresh_token: str) -> None:
    """Delete a refresh token so it cannot be used again."""
    await redis.delete(build_redis_key(refresh_token))


def build_redis_key(refresh_token: str) -> str:
    """Return the Redis key that stores a refresh token's user id."""
    # Redis keeps only a SHA-256 hash of each token, so a copy of the Redis data cannot be used to
    # sign in. The token is random, so a fast hash is enough; it needs no slow password hash.
    return REDIS_KEY_PREFIX + hashlib.sha256(refresh_token.encode()).hexdigest()
