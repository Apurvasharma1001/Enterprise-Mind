"""A sync status channel that also keeps the repository ids it announces, for tests to read."""

from uuid import uuid4

from redis.asyncio import Redis

from app.events.sync_status import SyncStatusChannel


class RecordingChannel(SyncStatusChannel):
    """Keeps each announced id and publishes it on a channel of the test's own."""

    def __init__(self, redis: Redis) -> None:
        # Every Redis database shares one set of channels, so a running app's announcements must
        # not reach a test, nor a test's reach the app.
        super().__init__(redis, f"sync-status-test-{uuid4().hex}")
        self.announced: list[int] = []

    async def announce(self, repository_id: int) -> None:
        self.announced.append(repository_id)
        await super().announce(repository_id)
