"""The sync status stream: the repositories in scope, then each one again when it changes (D-45).

A page that shows repositories keeps the stream open. Every repository it sends is read with the
user's scope, so a change to a repository outside the scope never reaches the user.
"""

import time
from collections.abc import AsyncGenerator, AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.sse import EventSourceResponse, ServerSentEvent
from redis.asyncio.client import PubSub
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import DatabaseSession, StatusChannel
from app.api.repositories import RepositoryResponse
from app.auth.access_scope import AccessScope, resolve_access_scope
from app.auth.dependencies import CurrentScope
from app.auth.tokens import ACCESS_TOKEN_LIFETIME
from app.db.models import User
from app.db.repositories.projects import get_repository, list_repositories
from app.events.sync_status import read_announcement

router = APIRouter(prefix="/events", tags=["events"])

# The client opens a new stream when one ends, with a fresh access token. Ending each stream after
# a token's lifetime means none outlives the sign-in that opened it by more than that.
STREAM_LIFETIME = ACCESS_TOKEN_LIFETIME
# The first event lists every repository in scope, so a client that opens the stream again can
# replace its list; each later event is one repository whose sync status changed.
REPOSITORIES_EVENT = "repositories"
REPOSITORY_EVENT = "repository"


async def subscribe_to_sync_status(status_channel: StatusChannel) -> AsyncIterator[PubSub]:
    # Subscribed before the stream reads the repositories, so no change made after that read is
    # missed. FastAPI closes a dependency only after the stream has ended.
    async with status_channel.subscribe() as subscription:
        yield subscription


SyncStatusSubscription = Annotated[PubSub, Depends(subscribe_to_sync_status)]


@router.get("/sync", response_class=EventSourceResponse)
async def stream_sync_status(
    session: DatabaseSession, scope: CurrentScope, subscription: SyncStatusSubscription
) -> AsyncGenerator[ServerSentEvent, None]:
    """Send the repositories in scope, then a repository again each time its sync status changes."""
    ends_at = time.monotonic() + STREAM_LIFETIME.total_seconds()
    repositories = await list_repositories(session, scope)
    await end_read(session)
    listed = [RepositoryResponse.model_validate(repository) for repository in repositories]
    yield ServerSentEvent(data=listed, event=REPOSITORIES_EVENT)
    while (seconds_left := ends_at - time.monotonic()) > 0:
        repository_id = await read_announcement(subscription, seconds_left)
        if repository_id is None:
            continue
        current_scope = await read_current_scope(session, scope.user_id)
        if current_scope is None:
            return
        repository = await get_repository(session, current_scope, repository_id)
        await end_read(session)
        if repository is not None:
            changed = RepositoryResponse.model_validate(repository)
            yield ServerSentEvent(data=changed, event=REPOSITORY_EVENT)


async def read_current_scope(session: AsyncSession, user_id: int) -> AccessScope | None:
    """The user's scope as it is now, or None once the user is deactivated or removed."""
    # Read again for every change, as every request reads it, so a user who is deactivated or
    # moved to another team stops getting what they may no longer see while the stream is open.
    user = await session.get(User, user_id)
    if user is None or not user.is_active:
        return None
    return await resolve_access_scope(session, user)


async def end_read(session: AsyncSession) -> None:
    # The session lasts as long as the stream. Committing ends the read's transaction, so the stream
    # holds no connection while it waits; expunging makes the session forget the objects it read,
    # so the next read takes the rows as they are then rather than the objects kept from before.
    await session.commit()
    session.expunge_all()
