"""Ask the workers to sync a repository (Section 3.3, D-42)."""

import logging

from aiokafka.errors import KafkaError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Repository, SyncJob, SyncReason
from app.db.repositories.sync_jobs import create_sync_job, fail_sync_job
from app.events.producer import EventProducer
from app.events.sync_status import SyncStatusChannel
from app.events.topics import SyncRequested, Topic

logger = logging.getLogger(__name__)


async def request_sync(
    session: AsyncSession,
    producer: EventProducer,
    status_channel: SyncStatusChannel,
    repository: Repository,
    reason: SyncReason,
) -> SyncJob:
    """Commit the session with a new sync job, send the request that starts it, and announce it."""
    job = await create_sync_job(session, repository, reason)
    # Committed before the request is sent, so the sync-worker always finds the job it names.
    await session.commit()
    try:
        await producer.send(
            Topic.SYNC_REQUESTED, SyncRequested(repository_id=repository.id, sync_job_id=job.id)
        )
    except KafkaError as error:
        # No worker would ever start a job whose request was not sent, so it is closed now.
        logger.error("sync request for repository %s not sent: %s", repository.id, error)
        await fail_sync_job(session, job.id, f"the sync request could not be sent: {error}")
        await session.commit()
    # The repository is queued, or failed when Kafka did not take the request.
    await status_channel.announce(repository.id)
    return job
