"""Read GitHub's rate limit headers and decide when requests must stop (FR-21)."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx

# The workers share one token, and each one only knows the budget its own last reply showed. A
# client stops while this many requests are left, so the others can finish what they started.
RATE_LIMIT_RESERVE = 50
# GitHub's documentation asks clients to wait at least this long after a secondary rate limit
# reply that names no time.
SECONDARY_LIMIT_WAIT = timedelta(minutes=1)


class RateLimitExhausted(Exception):
    """The GitHub budget is used up until retry_at; the caller decides how to wait."""

    def __init__(self, retry_at: datetime) -> None:
        super().__init__(f"GitHub rate limit reached, retry after {retry_at.isoformat()}")
        self.retry_at = retry_at


@dataclass(frozen=True)
class RateLimit:
    remaining: int
    reset_at: datetime


def read_rate_limit(response: httpx.Response) -> RateLimit | None:
    """Read the budget a reply reports, or None when it carries no rate limit headers."""
    remaining = response.headers.get("x-ratelimit-remaining")
    reset = response.headers.get("x-ratelimit-reset")
    if remaining is None or reset is None:
        return None
    # x-ratelimit-reset is in seconds since the Unix epoch, in UTC.
    return RateLimit(remaining=int(remaining), reset_at=datetime.fromtimestamp(int(reset), UTC))


def check_budget(rate_limit: RateLimit | None) -> None:
    """Raise RateLimitExhausted when only the reserve is left and the hour has not reset yet."""
    if rate_limit is None:
        return
    if rate_limit.remaining <= RATE_LIMIT_RESERVE and rate_limit.reset_at > datetime.now(UTC):
        raise RateLimitExhausted(rate_limit.reset_at)


def is_rate_limited(response: httpx.Response) -> bool:
    """Tell whether GitHub refused the request because of its primary or secondary rate limit."""
    if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
        return True
    # A 403 is also an ordinary refusal; only these headers mark it as a rate limit.
    return response.status_code == httpx.codes.FORBIDDEN and (
        "retry-after" in response.headers or response.headers.get("x-ratelimit-remaining") == "0"
    )


def read_retry_time(response: httpx.Response) -> datetime:
    """Work out when a rate-limited request may be sent again, in the order GitHub documents."""
    retry_after = response.headers.get("retry-after")
    if retry_after is not None:
        return datetime.now(UTC) + timedelta(seconds=int(retry_after))
    rate_limit = read_rate_limit(response)
    if rate_limit is not None and rate_limit.remaining == 0:
        return rate_limit.reset_at
    return datetime.now(UTC) + SECONDARY_LIMIT_WAIT
