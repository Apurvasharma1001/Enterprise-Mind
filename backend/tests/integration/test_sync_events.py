import asyncio
import json
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import aclosing, asynccontextmanager
from datetime import timedelta

import pytest
from fastapi.sse import ServerSentEvent
from httpx import AsyncClient
from sqlalchemy import Update, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api import sync_events
from app.api.sync_events import REPOSITORIES_EVENT, REPOSITORY_EVENT, stream_sync_status
from app.auth.access_scope import resolve_access_scope
from app.db.models import Repository, SyncStatus, Team, User
from tests.recording_channel import RecordingChannel

pytestmark = pytest.mark.anyio

AuthHeader = Callable[[User], dict[str, str]]
EventStream = AsyncGenerator[ServerSentEvent, None]
# Long enough for a slow machine; a passing test waits only as long as an event takes to arrive.
WAIT_SECONDS = 5.0


@asynccontextmanager
async def open_stream(
    session: AsyncSession, user: User, status_channel: RecordingChannel
) -> AsyncIterator[EventStream]:
    """The user's stream, as the route runs it once FastAPI has resolved its dependencies.

    The test client returns a reply only after it has ended, so these tests read the stream's
    events from the route itself.
    """
    scope = await resolve_access_scope(session, user)
    async with (
        status_channel.subscribe() as subscription,
        aclosing(stream_sync_status(session, scope, subscription)) as stream,
    ):
        yield stream


async def next_event(stream: EventStream) -> ServerSentEvent:
    return await asyncio.wait_for(anext(stream), WAIT_SECONDS)


async def change_elsewhere(
    session_factory: async_sessionmaker[AsyncSession], statement: Update
) -> None:
    """Run the change in a session of its own, as a worker or another request would.

    A change made in the stream's session would also update the objects that session holds, and
    hide a stream that sends them instead of the rows as they are now.
    """
    async with session_factory() as other_session:
        await other_session.execute(statement)
        await other_session.commit()


async def test_supervisor_with_two_teams_starts_with_both_teams_repositories_and_nothing_else(
    session: AsyncSession,
    demo_users: dict[str, User],
    linked_repositories: dict[str, Repository],
    status_channel: RecordingChannel,
) -> None:
    async with open_stream(session, demo_users["Kavya"], status_channel) as stream:
        event = await next_event(stream)

    assert event.event == REPOSITORIES_EVENT
    assert [repository.name for repository in event.data] == ["deploy-pipeline", "payment-gateway"]


async def test_member_gets_a_repository_in_scope_again_when_its_status_changes(
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    demo_users: dict[str, User],
    linked_repositories: dict[str, Repository],
    status_channel: RecordingChannel,
) -> None:
    deploy_pipeline_id = linked_repositories["Deploy Pipeline"].id
    sales_dashboard_id = linked_repositories["Sales Dashboard"].id

    async with open_stream(session, demo_users["Rohan"], status_channel) as stream:
        await next_event(stream)
        for repository_id in (sales_dashboard_id, deploy_pipeline_id):
            changed = update(Repository).where(Repository.id == repository_id)
            await change_elsewhere(session_factory, changed.values(sync_status=SyncStatus.SYNCING))
            await status_channel.announce(repository_id)
        event = await next_event(stream)

    # The change to the Analytics team's repository was skipped.
    assert event.event == REPOSITORY_EVENT
    assert (event.data.id, event.data.sync_status) == (deploy_pipeline_id, SyncStatus.SYNCING)


async def test_member_moved_to_another_team_gets_only_their_new_teams_changes(
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    linked_repositories: dict[str, Repository],
    status_channel: RecordingChannel,
) -> None:
    rohan_id = demo_users["Rohan"].id
    analytics_id = demo_teams["Analytics"].id
    deploy_pipeline_id = linked_repositories["Deploy Pipeline"].id
    sales_dashboard_id = linked_repositories["Sales Dashboard"].id

    async with open_stream(session, demo_users["Rohan"], status_channel) as stream:
        await next_event(stream)
        moved = update(User).where(User.id == rohan_id).values(team_id=analytics_id)
        await change_elsewhere(session_factory, moved)
        await status_channel.announce(deploy_pipeline_id)
        await status_channel.announce(sales_dashboard_id)
        event = await next_event(stream)

    assert event.data.id == sales_dashboard_id


async def test_stream_of_a_deactivated_user_ends_at_the_next_change(
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    demo_users: dict[str, User],
    linked_repositories: dict[str, Repository],
    status_channel: RecordingChannel,
) -> None:
    rohan_id = demo_users["Rohan"].id
    deploy_pipeline_id = linked_repositories["Deploy Pipeline"].id

    async with open_stream(session, demo_users["Rohan"], status_channel) as stream:
        await next_event(stream)
        deactivated = update(User).where(User.id == rohan_id).values(is_active=False)
        await change_elsewhere(session_factory, deactivated)
        await status_channel.announce(deploy_pipeline_id)

        with pytest.raises(StopAsyncIteration):
            await next_event(stream)


async def test_stream_ends_after_its_lifetime(
    session: AsyncSession,
    demo_users: dict[str, User],
    linked_repositories: dict[str, Repository],
    status_channel: RecordingChannel,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sync_events, "STREAM_LIFETIME", timedelta(seconds=0.2))

    async with open_stream(session, demo_users["Rohan"], status_channel) as stream:
        await next_event(stream)

        with pytest.raises(StopAsyncIteration):
            await next_event(stream)


async def test_stream_needs_a_signed_in_user(client: AsyncClient) -> None:
    reply = await client.get("/api/events/sync")

    assert reply.status_code == 401


async def test_stream_answers_with_server_sent_events(
    client: AsyncClient,
    demo_users: dict[str, User],
    linked_repositories: dict[str, Repository],
    auth_header: AuthHeader,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A stream with no time left ends after its first event, so the test client can return it.
    monkeypatch.setattr(sync_events, "STREAM_LIFETIME", timedelta(0))

    reply = await client.get("/api/events/sync", headers=auth_header(demo_users["Rohan"]))

    assert reply.status_code == 200
    assert reply.headers["content-type"].startswith("text/event-stream")
    fields = dict(line.split(": ", 1) for line in reply.text.strip().splitlines())
    assert fields["event"] == REPOSITORIES_EVENT
    assert [repository["name"] for repository in json.loads(fields["data"])] == ["deploy-pipeline"]
