"""The sync-worker: brings a repository's clone and GitHub facts up to date (FR-10, FR-18, D-42).

Run from the backend folder: uv run python -m app.workers.sync_worker
"""

import asyncio
import logging
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import get_settings
from app.db.models import Repository, SyncJob, SyncJobStatus, SyncStatus
from app.db.repositories.repository_links import MAX_REPOSITORY_SIZE_KB, MAX_REPOSITORY_SIZE_MB
from app.db.repositories.sync_jobs import (
    close_replaced_jobs,
    fail_sync_job,
    update_repository_status,
)
from app.db.session import create_database_engine, create_session_factory
from app.events.producer import EventProducer
from app.events.sync_status import SyncStatusChannel
from app.events.topics import SnapshotReady, SyncRequested, Topic
from app.github.client import (
    GitHubClient,
    GitHubTokenMissing,
    RepositoryNotFound,
    RepositoryNotPublic,
    create_github_client,
)
from app.github.cloner import (
    ChangedPaths,
    clone_repository,
    fetch_branch,
    has_commit,
    list_changed_paths,
)
from app.github.repository_facts import (
    GitHubIssue,
    GitHubMilestone,
    GitHubRelease,
    RepositoryDetails,
)
from app.github.repository_url import RepositoryReference, build_clone_url
from app.knowledge.postgres_writer import replace_issues, replace_milestones, replace_releases
from app.workers.consumer import Worker, run_worker

logger = logging.getLogger(__name__)

# Kafka refuses a message over 1 MiB (1,048,576 bytes); this leaves room for the key and headers.
MAX_SNAPSHOT_BYTES = 1_000_000
PARTIAL_CLONE_SUFFIX = ".partial"


class RepositoryNotSyncable(Exception):
    """GitHub no longer shows this repository publicly, or it is too large; retrying cannot help."""


@dataclass(frozen=True)
class GitHubLists:
    """What GitHub keeps about a repository beside its code, read at every sync."""

    languages: list[str]
    issues: list[GitHubIssue]
    releases: list[GitHubRelease]
    milestones: list[GitHubMilestone]


@dataclass(frozen=True)
class SyncWorker:
    """Runs sync jobs: refreshes a repository's details, its clone and GitHub's lists."""

    session_factory: async_sessionmaker[AsyncSession]
    github: GitHubClient
    producer: EventProducer
    status_channel: SyncStatusChannel
    clones_path: Path

    async def handle(self, request: SyncRequested) -> None:
        """Run the job a request names once; a job already synced has its snapshot sent again."""
        async with self.session_factory() as session:
            job = await session.get(SyncJob, request.sync_job_id)
            if job is None:
                logger.warning("sync job %s not found; request skipped", request.sync_job_id)
                return
            if job.status == SyncJobStatus.SYNCING:
                snapshot = await self.run_sync(session, job)
            elif job.status == SyncJobStatus.ANALYZING and job.head_sha is not None:
                # The sync was stored, but the worker may have stopped before sending the
                # snapshot. Its lists of paths were not kept, so it asks for a full rebuild.
                snapshot = build_snapshot(job, job.head_sha, None)
            else:
                logger.info("sync job %s is past the sync stage; request skipped", job.id)
                return
        if snapshot is not None:
            await self.producer.send(Topic.SNAPSHOT_READY, snapshot)

    async def handle_failure(self, request: SyncRequested, error: str) -> None:
        """Close the job of a request that kept failing, with the last error."""
        async with self.session_factory() as session:
            await fail_sync_job(session, request.sync_job_id, error)
            await session.commit()
        await self.status_channel.announce(request.repository_id)

    async def run_sync(self, session: AsyncSession, job: SyncJob) -> SnapshotReady | None:
        """Sync the job's repository, then store its facts and the next stage in one transaction."""
        repository = await session.get_one(Repository, job.repository_id)
        await close_replaced_jobs(session, job)
        await update_repository_status(session, job, SyncStatus.SYNCING)
        await session.commit()
        await self.status_channel.announce(repository.id)
        try:
            await self.refresh_details(repository)
        except RepositoryNotSyncable as error:
            await fail_sync_job(session, job.id, str(error))
            await session.commit()
            await self.status_channel.announce(repository.id)
            return None
        head_sha, changes = await self.update_clone(repository)
        lists = await self.read_github_lists(repository)
        # Nothing is written while git and GitHub work, so the transaction, and the lock it holds
        # on the repository's row, lasts only as long as these writes.
        repository.languages = lists.languages
        await replace_issues(session, repository.id, lists.issues)
        await replace_releases(session, repository.id, lists.releases)
        await replace_milestones(session, repository.id, lists.milestones)
        job.status = SyncJobStatus.ANALYZING
        job.head_sha = head_sha
        await session.commit()
        # GitHub's details, such as the stars or a new name, show on the repository at once.
        await self.status_channel.announce(repository.id)
        logger.info("synced repository %s at %s for sync job %s", repository.id, head_sha, job.id)
        return build_snapshot(job, head_sha, changes)

    async def refresh_details(self, repository: Repository) -> None:
        """Take GitHub's details into the repository object if they changed since the last sync."""
        details = await self.read_changed_details(repository)
        if details is None:
            return
        full_name = reference_of(repository).full_name
        # A repository deleted and made again under the same name has a new id.
        if details.github_id != repository.github_id:
            raise RepositoryNotSyncable(f"GitHub now has a different repository at {full_name}")
        if details.size_kb > MAX_REPOSITORY_SIZE_KB:
            raise RepositoryNotSyncable(
                f"{full_name} is larger than the {MAX_REPOSITORY_SIZE_MB} MB limit"
            )
        # RepositoryDetails names its fields after the table's columns. The new owner, name and
        # default branch are used at once, and written with the sync's other facts.
        for column, value in asdict(details).items():
            setattr(repository, column, value)

    async def read_changed_details(self, repository: Repository) -> RepositoryDetails | None:
        reference = reference_of(repository)
        try:
            if repository.etag is None:
                return await self.github.get_repository(reference)
            return await self.github.get_repository_if_changed(reference, repository.etag)
        except (RepositoryNotFound, RepositoryNotPublic) as error:
            raise RepositoryNotSyncable(
                f"GitHub has no public repository at {reference.full_name}"
            ) from error

    async def update_clone(self, repository: Repository) -> tuple[str, ChangedPaths | None]:
        """Bring the clone up to date; list the paths changed since the last synced commit."""
        # GitHub's id stays with the repository when the database is rebuilt and its rows get new
        # ids, so a folder never holds the clone of another repository.
        clone_path = self.clones_path / str(repository.github_id)
        if clone_path.exists():
            head_sha = await fetch_branch(clone_path, repository.default_branch)
        else:
            head_sha = await clone_into(clone_path, build_clone_url(reference_of(repository)))
        last_synced_sha = repository.last_synced_sha
        if last_synced_sha is None or not await has_commit(clone_path, last_synced_sha):
            return head_sha, None
        return head_sha, await list_changed_paths(clone_path, last_synced_sha, head_sha)

    async def read_github_lists(self, repository: Repository) -> GitHubLists:
        # The ETag covers the repository's details, not these lists: an edited issue or a new
        # release need not change it, so the lists are read at every sync.
        reference = reference_of(repository)
        languages = await self.github.list_languages(reference)
        return GitHubLists(
            # GitHub counts the bytes of code in each language; the most comes first.
            languages=sorted(languages, key=lambda name: languages[name], reverse=True),
            issues=await self.github.list_issues(reference),
            releases=await self.github.list_releases(reference),
            milestones=await self.github.list_milestones(reference),
        )


async def clone_into(clone_path: Path, clone_url: str) -> str:
    # git leaves a half-made folder behind when it is stopped. Cloning under another name and
    # renaming the folder once git is done means a folder named after a repository always holds
    # a whole clone.
    partial_path = clone_path.with_name(clone_path.name + PARTIAL_CLONE_SUFFIX)
    if partial_path.exists():
        shutil.rmtree(partial_path)
    head_sha = await clone_repository(clone_url, partial_path)
    partial_path.rename(clone_path)
    return head_sha


def reference_of(repository: Repository) -> RepositoryReference:
    return RepositoryReference(owner=repository.owner, name=repository.name)


def build_snapshot(job: SyncJob, head_sha: str, changes: ChangedPaths | None) -> SnapshotReady:
    """The snapshot event, which asks for a full rebuild without the paths or with too many."""
    if changes is not None:
        snapshot = SnapshotReady(
            repository_id=job.repository_id,
            sync_job_id=job.id,
            head_sha=head_sha,
            full_rebuild=False,
            changed_paths=changes.changed,
            deleted_paths=changes.deleted,
        )
        if len(snapshot.model_dump_json().encode()) <= MAX_SNAPSHOT_BYTES:
            return snapshot
    return SnapshotReady(
        repository_id=job.repository_id,
        sync_job_id=job.id,
        head_sha=head_sha,
        full_rebuild=True,
        changed_paths=[],
        deleted_paths=[],
    )


async def run_sync_worker() -> None:
    settings = get_settings()
    engine = create_database_engine(settings)
    try:
        async with (
            create_github_client(settings) as github,
            EventProducer(settings.kafka_bootstrap_servers) as producer,
            Redis.from_url(settings.redis_url) as redis,
        ):
            sync_worker = SyncWorker(
                create_session_factory(engine),
                github,
                producer,
                SyncStatusChannel(redis),
                settings.clones_path,
            )
            worker = Worker(
                "sync-worker",
                Topic.SYNC_REQUESTED,
                SyncRequested,
                sync_worker.handle,
                sync_worker.handle_failure,
            )
            await run_worker(worker, settings.kafka_bootstrap_servers)
    finally:
        await engine.dispose()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        asyncio.run(run_sync_worker())
    except GitHubTokenMissing as error:
        raise SystemExit(f"Sync-worker not started: {error}") from None
    except KeyboardInterrupt:
        # The request being handled was not committed, so it is handled again at the next start.
        logger.info("sync-worker stopped")


if __name__ == "__main__":
    main()
