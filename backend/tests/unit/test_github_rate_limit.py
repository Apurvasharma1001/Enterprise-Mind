from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.github.rate_limit import (
    RATE_LIMIT_RESERVE,
    RateLimit,
    RateLimitExhausted,
    check_budget,
    is_rate_limited,
    read_retry_time,
)


def seconds_until(moment: datetime) -> float:
    return (moment - datetime.now(UTC)).total_seconds()


def test_requests_stop_while_only_the_reserve_is_left() -> None:
    reset_at = datetime.now(UTC) + timedelta(minutes=30)

    with pytest.raises(RateLimitExhausted) as raised:
        check_budget(RateLimit(remaining=RATE_LIMIT_RESERVE, reset_at=reset_at))

    assert raised.value.retry_at == reset_at


def test_requests_go_on_once_the_reset_time_has_passed() -> None:
    reset_at = datetime.now(UTC) - timedelta(seconds=1)

    check_budget(RateLimit(remaining=0, reset_at=reset_at))


def test_used_up_budget_waits_until_the_reset_time() -> None:
    reset_at = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
    headers = {"x-ratelimit-remaining": "0", "x-ratelimit-reset": str(int(reset_at.timestamp()))}
    response = httpx.Response(403, headers=headers)

    assert is_rate_limited(response)
    assert read_retry_time(response) == reset_at


def test_secondary_limit_waits_as_long_as_retry_after_says() -> None:
    response = httpx.Response(429, headers={"retry-after": "120"})

    assert is_rate_limited(response)
    assert 110 < seconds_until(read_retry_time(response)) <= 120


def test_secondary_limit_without_a_time_waits_a_minute() -> None:
    response = httpx.Response(429)

    assert is_rate_limited(response)
    assert 50 < seconds_until(read_retry_time(response)) <= 60


def test_forbidden_with_budget_left_is_not_a_rate_limit() -> None:
    response = httpx.Response(403, headers={"x-ratelimit-remaining": "4999"})

    assert not is_rate_limited(response)
