"""The index-worker: puts each sync job's commit into the search index and the knowledge graph.

See FR-19, D-44, D-55 and D-58.

Run from the backend folder: uv run python -m app.workers.index_worker
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from neo4j import AsyncDriver
from qdrant_client import AsyncQdrantClient
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analysis.chunker import chunk_files
from app.config import get_settings
from app.db.models import Repository, RepositoryFile, SyncJob, SyncJobStatus, SyncStatus
from app.db.repositories.sync_jobs import (
    close_if_replaced,
    fail_sync_job,
    update_repository_status,
)
from app.db.session import create_database_engine, create_session_factory
from app.events.producer import EventProducer
from app.events.sync_status import SyncStatusChannel
from app.events.topics import AnalysisReady, KnowledgeUpdated, Topic
from app.github.cloner import read_files
from app.knowledge.graph_writer import copy_to_graph, create_constraints, create_graph_driver
from app.knowledge.vector_writer import ChunkIndex, IndexChanges
from app.retrieval.model_service_client import ModelServiceClient
from app.workers.consumer import Worker, run_worker

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IndexWorker:
    """Indexes the files of sync jobs whose facts are stored, and finishes the jobs."""

    session_factory: async_sessionmaker[AsyncSession]
    producer: EventProducer
    status_channel: SyncStatusChannel
    chunk_index: ChunkIndex
    graph: AsyncDriver
    clones_path: Path

    async def handle(self, ready: AnalysisReady) -> None:
        """Run the job an event names once; a job already finished has its event sent again."""
        async with self.session_factory() as session:
            job = await session.get(SyncJob, ready.sync_job_id)
            if job is None:
                logger.warning("sync job %s not found; event skipped", ready.sync_job_id)
                return
            if job.status == SyncJobStatus.INDEXING and job.head_sha is not None:
                updated = await self.run_indexing(session, job, job.head_sha)
            elif job.status == SyncJobStatus.SUCCEEDED and job.head_sha is not None:
                # The job was finished, but the worker may have stopped before sending the event.
                updated = await self.build_knowledge_updated(session, job, job.head_sha)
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

    async def run_indexing(
        self, session: AsyncSession, job: SyncJob, head_sha: str
    ) -> KnowledgeUpdated | None:
        """Index the job's commit, then record it as its repository's synced one."""
        repository = await session.get_one(Repository, job.repository_id)
        paths = await list_file_paths(session, repository.id)
        # The analysis-worker stores a newer job's files together with that job's next stage. So
        # if no newer job is found after the paths were read, they are the paths of this commit.
        if await close_replaced_job(session, job):
            return None
        # Embedding can take a minute. Ending the transaction first releases the table locks its
        # reads hold, as in the analysis-worker.
        await session.commit()
        changes = await self.update_index(repository, head_sha, paths)
        await copy_to_graph(self.graph, session, [repository.id])
        # A newer job can have stored its files in the meantime.
        if await close_replaced_job(session, job):
            return None
        await finish_job(session, job, repository, head_sha)
        await self.status_channel.announce(repository.id)
        logger.info(
            "indexed repository %s at %s for sync job %s: %s chunks added, %s deleted",
            repository.id,
            head_sha,
            job.id,
            changes.added,
            changes.deleted,
        )
        return await self.build_knowledge_updated(session, job, head_sha)

    async def update_index(
        self, repository: Repository, head_sha: str, paths: list[str]
    ) -> IndexChanges:
        """Make the index hold the chunks of a commit's files."""
        # The files come from the commit itself, because the analysis-worker may already have
        # checked out a newer one in the same clone.
        clone_path = self.clones_path / str(repository.github_id)
        content_of_path = await read_files(clone_path, head_sha, paths)
        # Cutting thousands of files takes seconds, so a thread does it and the event loop stays
        # free for Kafka's heartbeat.
        chunks = await asyncio.to_thread(
            chunk_files, content_of_path, f"{repository.owner}/{repository.name}"
        )
        return await self.chunk_index.replace_chunks(repository.github_id, head_sha, chunks)

    async def build_knowledge_updated(
        self, session: AsyncSession, job: SyncJob, head_sha: str
    ) -> KnowledgeUpdated:
        repository = await session.get_one(Repository, job.repository_id)
        return KnowledgeUpdated(
            repository_id=repository.id,
            sync_job_id=job.id,
            head_sha=head_sha,
            chunk_count=await self.chunk_index.count_chunks(repository.github_id),
        )


async def list_file_paths(session: AsyncSession, repository_id: int) -> list[str]:
    """List the paths of a repository's file inventory.

    The worker acts for the whole system rather than for one user, so this takes no access scope.
    """
    query = select(RepositoryFile.path).where(RepositoryFile.repository_id == repository_id)
    return list(await session.scalars(query.order_by(RepositoryFile.path)))


async def close_replaced_job(session: AsyncSession, job: SyncJob) -> bool:
    """Close the job if a newer one has caught up with it, and tell whether it did."""
    if not await close_if_replaced(session, job):
        return False
    await session.commit()
    logger.info("sync job %s was replaced by a newer one; event skipped", job.id)
    return True


async def finish_job(
    session: AsyncSession, job: SyncJob, repository: Repository, head_sha: str
) -> None:
    """Record the job's commit as its repository's synced one and close the job."""
    finished_at = datetime.now(UTC)
    # The stored facts and the index are this commit's even while a newer job is under way.
    repository.last_synced_sha = head_sha
    repository.last_synced_at = finished_at
    await update_repository_status(session, job, SyncStatus.INDEXED)
    job.status = SyncJobStatus.SUCCEEDED
    job.finished_at = finished_at
    await session.commit()


async def run_index_worker() -> None:
    settings = get_settings()
    engine = create_database_engine(settings)
    qdrant = AsyncQdrantClient(url=settings.qdrant_url)
    try:
        async with (
            EventProducer(settings.kafka_bootstrap_servers) as producer,
            Redis.from_url(settings.redis_url) as redis,
            ModelServiceClient(settings.model_service_url) as model_service,
            create_graph_driver(settings) as graph,
        ):
            chunk_index = ChunkIndex(qdrant, model_service)
            await chunk_index.create_if_missing()
            await create_constraints(graph)
            index_worker = IndexWorker(
                create_session_factory(engine),
                producer,
                SyncStatusChannel(redis),
                chunk_index,
                graph,
                settings.clones_path,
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
        await qdrant.close()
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
