"""The index-worker: finishes each sync job and records its commit as synced (FR-20, D-44).

Run from the backend folder: uv run python -m app.workers.index_worker
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import get_settings
from app.db.models import Repository, SyncJob, SyncJobStatus, SyncStatus
from app.db.repositories.sync_jobs import (
    close_if_replaced,
    fail_sync_job,
    update_repository_status,
)
from app.db.session import create_database_engine, create_session_factory
from app.events.producer import EventProducer
from app.events.sync_status import SyncStatusChannel
from app.events.topics import AnalysisReady, KnowledgeUpdated, Topic
from app.workers.consumer import Worker, run_worker

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IndexWorker:
    """Finishes sync jobs whose facts are stored and marks their repositories indexed."""

    session_factory: async_sessionmaker[AsyncSession]
    producer: EventProducer
    status_channel: SyncStatusChannel

    async def handle(self, ready: AnalysisReady) -> None:
        """Finish the job an event names once; a job already finished has its event sent again."""
        async with self.session_factory() as session:
            job = await session.get(SyncJob, ready.sync_job_id)
            if job is None:
                logger.warning("sync job %s not found; event skipped", ready.sync_job_id)
                return
            if job.status == SyncJobStatus.INDEXING and job.head_sha is not None:
                updated = await self.finish_job(session, job, job.head_sha)
            elif job.status == SyncJobStatus.SUCCEEDED and job.head_sha is not None:
                # The job was finished, but the worker may have stopped before sending the event.
                updated = build_knowledge_updated(job, job.head_sha)
            else:
                logger.info("sync job %s is past the indexing stage; event skipped", job.id)
                return
        if updated is not None:
            await self.producer.send(Topic.KNOWLEDGE_UPDATED, updated)

    async def handle_failure(self, ready: AnalysisReady, error: str) -> None:
        """Close the job of an event that kept failing, with the last error."""
        async with self.session_factory() as session:
            await fail_sync_job(session, ready.sync_job_id, error)
            await session.commit()
        await self.status_channel.announce(ready.repository_id)

    async def finish_job(
        self, session: AsyncSession, job: SyncJob, head_sha: str
    ) -> KnowledgeUpdated | None:
        """Record the job's commit as its repository's synced one and close the job."""
        if await close_if_replaced(session, job):
            await session.commit()
            logger.info("sync job %s was replaced by a newer one; event skipped", job.id)
            return None
        repository = await session.get_one(Repository, job.repository_id)
        finished_at = datetime.now(UTC)
        # The stored facts are this commit's even while a newer job is under way, and the next
        # sync lists the paths changed since it.
        repository.last_synced_sha = head_sha
        repository.last_synced_at = finished_at
        await update_repository_status(session, job, SyncStatus.INDEXED)
        job.status = SyncJobStatus.SUCCEEDED
        job.finished_at = finished_at
        await session.commit()
        await self.status_channel.announce(repository.id)
        logger.info("indexed repository %s at %s for sync job %s", repository.id, head_sha, job.id)
        return build_knowledge_updated(job, head_sha)


def build_knowledge_updated(job: SyncJob, head_sha: str) -> KnowledgeUpdated:
    return KnowledgeUpdated(repository_id=job.repository_id, sync_job_id=job.id, head_sha=head_sha)


async def run_index_worker() -> None:
    settings = get_settings()
    engine = create_database_engine(settings)
    try:
        async with (
            EventProducer(settings.kafka_bootstrap_servers) as producer,
            Redis.from_url(settings.redis_url) as redis,
        ):
            index_worker = IndexWorker(
                create_session_factory(engine), producer, SyncStatusChannel(redis)
            )
            worker = Worker(
                "index-worker",
                Topic.ANALYSIS_READY,
                AnalysisReady,
                index_worker.handle,
                index_worker.handle_failure,
            )
            await run_worker(worker, settings.kafka_bootstrap_servers)
    finally:
        await engine.dispose()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        asyncio.run(run_index_worker())
    except KeyboardInterrupt:
        # The event being handled was not committed, so it is handled again at the next start.
        logger.info("index-worker stopped")


if __name__ == "__main__":
    main()
