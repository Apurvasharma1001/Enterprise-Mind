"""The analysis-worker: stores the facts of each sync job's commit (FR-11 to FR-15, D-43).

Run from the backend folder: uv run python -m app.workers.analysis_worker
"""

import asyncio
import logging
from dataclasses import dataclass
from pathlib import Path

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analysis.repository_analysis import RepositoryAnalysis, analyze_clone
from app.config import get_settings
from app.db.models import Repository, SyncJob, SyncJobStatus
from app.db.repositories.sync_jobs import close_if_replaced, fail_sync_job
from app.db.session import create_database_engine, create_session_factory
from app.events.producer import EventProducer
from app.events.sync_status import SyncStatusChannel
from app.events.topics import AnalysisReady, SnapshotReady, Topic
from app.github.cloner import checkout_commit, has_commit
from app.knowledge.contributor_links import link_contributors
from app.knowledge.postgres_writer import (
    replace_checklist_items,
    replace_contributors,
    replace_datasets,
    replace_files,
    replace_technologies,
)
from app.workers.consumer import Worker, run_worker

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AnalysisWorker:
    """Runs the analyzers over a sync job's commit and stores what they find."""

    session_factory: async_sessionmaker[AsyncSession]
    producer: EventProducer
    status_channel: SyncStatusChannel
    clones_path: Path

    async def handle(self, snapshot: SnapshotReady) -> None:
        """Analyse a snapshot's job once; a job already analysed has its event sent again."""
        async with self.session_factory() as session:
            job = await session.get(SyncJob, snapshot.sync_job_id)
            if job is None:
                logger.warning("sync job %s not found; snapshot skipped", snapshot.sync_job_id)
                return
            if job.status == SyncJobStatus.ANALYZING and job.head_sha is not None:
                ready = await self.run_analysis(session, job, job.head_sha)
            elif job.status == SyncJobStatus.INDEXING and job.head_sha is not None:
                # The facts were stored, but the worker may have stopped before sending the event.
                ready = build_analysis_ready(job, job.head_sha)
            else:
                logger.info("sync job %s is past the analysis stage; snapshot skipped", job.id)
                return
        if ready is not None:
            await self.producer.send(Topic.ANALYSIS_READY, ready)

    async def handle_failure(self, snapshot: SnapshotReady, error: str) -> None:
        """Close the job of a snapshot that kept failing, with the last error."""
        async with self.session_factory() as session:
            await fail_sync_job(session, snapshot.sync_job_id, error)
            await session.commit()
        await self.status_channel.announce(snapshot.repository_id)

    async def run_analysis(
        self, session: AsyncSession, job: SyncJob, head_sha: str
    ) -> AnalysisReady | None:
        """Analyse the job's commit, then store the facts and the next stage in one transaction."""
        if await close_if_replaced(session, job):
            await session.commit()
            logger.info("sync job %s was replaced by a newer one; snapshot skipped", job.id)
            return None
        repository = await session.get_one(Repository, job.repository_id)
        # The analysis can take minutes. Ending the transaction first releases the table locks its
        # reads hold, which a migration would wait for while holding up every later query.
        await session.commit()
        clone_path = self.clones_path / str(repository.github_id)
        if not clone_path.exists() or not await has_commit(clone_path, head_sha):
            # Retrying cannot bring back a deleted clone or a commit that a force push and git's
            # clean-up removed; a new sync fetches the branch again.
            error = f"the clone does not hold commit {head_sha}; request a sync again"
            await fail_sync_job(session, job.id, error)
            await session.commit()
            await self.status_channel.announce(repository.id)
            return None
        await checkout_commit(clone_path, head_sha)
        analysis = await analyze_clone(clone_path, repository.languages or [])
        await store_analysis(session, repository.id, analysis)
        job.status = SyncJobStatus.INDEXING
        await session.commit()
        logger.info("analysed repository %s at %s for sync job %s", repository.id, head_sha, job.id)
        return build_analysis_ready(job, head_sha)


async def store_analysis(
    session: AsyncSession, repository_id: int, analysis: RepositoryAnalysis
) -> None:
    """Replace the repository's facts with the analysis and link its contributors to users."""
    await replace_files(session, repository_id, analysis.files)
    await replace_technologies(session, repository_id, analysis.technologies)
    await replace_datasets(session, repository_id, analysis.datasets)
    await replace_contributors(session, repository_id, analysis.contributors)
    await replace_checklist_items(session, repository_id, analysis.checklist_items)
    await link_contributors(session)


def build_analysis_ready(job: SyncJob, head_sha: str) -> AnalysisReady:
    return AnalysisReady(repository_id=job.repository_id, sync_job_id=job.id, head_sha=head_sha)


async def run_analysis_worker() -> None:
    settings = get_settings()
    engine = create_database_engine(settings)
    try:
        async with (
            EventProducer(settings.kafka_bootstrap_servers) as producer,
            Redis.from_url(settings.redis_url) as redis,
        ):
            analysis_worker = AnalysisWorker(
                create_session_factory(engine),
                producer,
                SyncStatusChannel(redis),
                settings.clones_path,
            )
            worker = Worker(
                "analysis-worker",
                Topic.SNAPSHOT_READY,
                SnapshotReady,
                analysis_worker.handle,
                analysis_worker.handle_failure,
            )
            await run_worker(worker, settings.kafka_bootstrap_servers)
    finally:
        await engine.dispose()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        asyncio.run(run_analysis_worker())
    except KeyboardInterrupt:
        # The snapshot being handled was not committed, so it is handled again at the next start.
        logger.info("analysis-worker stopped")


if __name__ == "__main__":
    main()
