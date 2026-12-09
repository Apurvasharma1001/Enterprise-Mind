import logging
from uuid import uuid4

import pytest
from redis.asyncio import Redis

from app.events.sync_status import SyncStatusChannel, read_announcement

pytestmark = pytest.mark.anyio

# Nothing listens on port 1, so a connection to it is refused at once.
UNREACHABLE_REDIS_URL = "redis://localhost:1/0"
WAIT_SECONDS = 2.0


def new_channel(redis: Redis) -> SyncStatusChannel:
    # Every Redis database shares one set of channels, so each test uses a channel of its own.
    return SyncStatusChannel(redis, f"sync-status-test-{uuid4().hex}")


async def test_announcement_reaches_a_subscriber(redis: Redis) -> None:
    channel = new_channel(redis)

    async with channel.subscribe() as subscription:
        await channel.announce(42)

        assert await read_announcement(subscription, WAIT_SECONDS) == 42


async def test_subscriber_hears_nothing_from_another_channel(redis: Redis) -> None:
    channel, other_channel = new_channel(redis), new_channel(redis)

    async with channel.subscribe() as subscription:
        await other_channel.announce(42)

        assert await read_announcement(subscription, 0.2) is None


async def test_announcing_without_redis_logs_a_warning_and_raises_nothing(
    caplog: pytest.LogCaptureFixture,
) -> None:
    redis = Redis.from_url(UNREACHABLE_REDIS_URL)
    channel = new_channel(redis)

    with caplog.at_level(logging.WARNING, logger="app.events.sync_status"):
        await channel.announce(42)

    await redis.aclose()
    assert [record.getMessage().split(":")[0] for record in caplog.records] == [
        "sync status of repository 42 not announced"
    ]
