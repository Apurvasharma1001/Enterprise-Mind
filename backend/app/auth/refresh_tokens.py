import hashlib
import secrets
from datetime import timedelta

from redis.asyncio import Redis

REFRESH_TOKEN_LIFETIME = timedelta(days=7)
# The web pages send several requests at once. When the access token has run out, all of them bring
# the same refresh token, so a used one stays valid for a moment. If it worked only once, one
# request would get new tokens and the others would sign the person out.
REUSE_PERIOD = timedelta(seconds=30)
REFRESH_TOKEN_BYTES = 32
REDIS_KEY_PREFIX = "refresh_token:"


async def issue_refresh_token(redis: Redis, user_id: int) -> str:
    """Create a random refresh token for the user and store its hash until it expires."""
    refresh_token = secrets.token_urlsafe(REFRESH_TOKEN_BYTES)
    await redis.set(build_redis_key(refresh_token), user_id, ex=REFRESH_TOKEN_LIFETIME)
    return refresh_token


async def redeem_refresh_token(redis: Redis, refresh_token: str) -> int | None:
    """Return a refresh token's user id, or None if it is unknown or expired.

    A token that has been used stays valid for REUSE_PERIOD only.
    """
    user_id = await redis.getex(build_redis_key(refresh_token), ex=REUSE_PERIOD)
    return None if user_id is None else int(user_id)


async def revoke_refresh_token(redis: Redis, refresh_token: str) -> None:
    """Delete a refresh token so it cannot be used again."""
    await redis.delete(build_redis_key(refresh_token))


def build_redis_key(refresh_token: str) -> str:
    """Return the Redis key that stores a refresh token's user id."""
    # Redis keeps only a SHA-256 hash of each token, so a copy of the Redis data cannot be used to
    # sign in. The token is random, so a fast hash is enough; it needs no slow password hash.
    return REDIS_KEY_PREFIX + hashlib.sha256(refresh_token.encode()).hexdigest()
