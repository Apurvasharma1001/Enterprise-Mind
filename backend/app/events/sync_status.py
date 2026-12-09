"""Live sync status: a Redis channel that names each repository whose sync status changed.

The API and the workers announce a repository after committing a change that its reply shows.
A message carries only the repository's id; the sync status stream reads the repository again
with the user's scope (FR-20, D-45).
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from pydantic import BaseModel
from redis.asyncio import Redis
from redis.asyncio.client import PubSub
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

SYNC_STATUS_CHANNEL = "sync-status"
SUBSCRIBE_WAIT_SECONDS = 5.0


class SyncStatusChanged(BaseModel):
    repository_id: int


class SyncStatusChannel:
    """Announces sync status changes on a Redis channel and subscribes to them."""

    def __init__(self, redis: Redis, name: str = SYNC_STATUS_CHANNEL) -> None:
        self.redis = redis
        self.name = name

    async def announce(self, repository_id: int) -> None:
        """Tell every subscriber that the repository's sync status or synced commit changed."""
        message = SyncStatusChanged(repository_id=repository_id).model_dump_json()
        try:
            await self.redis.publish(self.name, message)
        except RedisError as error:
            # The change is committed, and a page shows it when it next reads the repository.
            # Only the live update is lost, which is no reason to fail the job.
            logger.warning("sync status of repository %s not announced: %s", repository_id, error)

    @asynccontextmanager
    async def subscribe(self) -> AsyncIterator[PubSub]:
        """Receive the channel's announcements for as long as the context lasts."""
        subscription = self.redis.pubsub()
        try:
            await subscription.subscribe(self.name)
            # Redis confirms a subscription once it is in place, and every announcement after that
            # reaches it. A caller that reads the current state next therefore misses no change.
            if await subscription.get_message(timeout=SUBSCRIBE_WAIT_SECONDS) is None:
                raise TimeoutError(f"Redis did not confirm the subscription to {self.name}")
            yield subscription
        finally:
            await subscription.aclose()


async def read_announcement(subscription: PubSub, wait_seconds: float) -> int | None:
    """Wait up to wait_seconds for an announcement and return its repository id, or None."""
    message = await subscription.get_message(ignore_subscribe_messages=True, timeout=wait_seconds)
    if message is None:
        return None
    return SyncStatusChanged.model_validate_json(message["data"]).repository_id
