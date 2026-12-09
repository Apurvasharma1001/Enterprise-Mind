from datetime import UTC, datetime, timedelta

import pytest

from app.events.topics import SyncReason, SyncRequested
from app.github.rate_limit import RateLimitExhausted
from app.workers.consumer import handle_with_retries

pytestmark = pytest.mark.anyio

NO_DELAYS = (0.0, 0.0)
EVENT = SyncRequested(repository_id=7, reason=SyncReason.LINKED, requested_by=None)


class FlakyHandler:
    """Raises the given errors, one per call, then succeeds; counts its calls."""

    def __init__(self, *errors: Exception) -> None:
        self.errors = list(errors)
        self.calls = 0

    async def __call__(self, event: SyncRequested) -> None:
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)


async def test_event_handled_at_once_reports_no_error() -> None:
    handler = FlakyHandler()

    assert await handle_with_retries(handler, EVENT, NO_DELAYS) is None
    assert handler.calls == 1


async def test_event_that_fails_once_is_handled_on_the_next_attempt() -> None:
    handler = FlakyHandler(ConnectionError("connection reset"))

    assert await handle_with_retries(handler, EVENT, NO_DELAYS) is None
    assert handler.calls == 2


async def test_event_that_keeps_failing_reports_its_last_error_after_three_attempts() -> None:
    handler = FlakyHandler(
        ConnectionError("connection reset"),
        TimeoutError("no answer"),
        ValueError("broken manifest"),
        ValueError("never reached"),
    )

    assert await handle_with_retries(handler, EVENT, NO_DELAYS) == "ValueError: broken manifest"
    assert handler.calls == 3


async def test_rate_limit_pause_does_not_count_as_a_failed_attempt() -> None:
    reset_time_passed = datetime.now(UTC) - timedelta(seconds=1)
    rate_limits = [RateLimitExhausted(reset_time_passed) for _ in range(4)]
    handler = FlakyHandler(*rate_limits, ConnectionError("connection reset"))

    assert await handle_with_retries(handler, EVENT, NO_DELAYS) is None
    assert handler.calls == 6
