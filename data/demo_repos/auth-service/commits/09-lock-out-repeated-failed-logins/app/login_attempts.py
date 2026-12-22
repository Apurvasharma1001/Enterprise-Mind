from redis import Redis

from app.config import Settings


def seconds_locked(redis: Redis, settings: Settings, email: str) -> int:
    key = redis_key(email)
    if int(redis.get(key) or 0) < settings.max_failed_logins:
        return 0
    # TTL answers -2 if the key expired since the read above; a lock of 1 second covers that.
    return max(redis.ttl(key), 1)


def record_failure(redis: Redis, settings: Settings, email: str) -> None:
    key = redis_key(email)
    failures = redis.incr(key)
    # The count expires 15 minutes after the first failure, and a lock 15 minutes after the
    # failure that reaches the limit.
    if failures == 1 or failures == settings.max_failed_logins:
        redis.expire(key, settings.lockout_minutes * 60)


def clear(redis: Redis, email: str) -> None:
    redis.delete(redis_key(email))


def redis_key(email: str) -> str:
    return f"failed-logins:{email}"
