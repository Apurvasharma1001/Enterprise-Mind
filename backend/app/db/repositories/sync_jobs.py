"""Sync jobs, which take a repository through the workers one stage at a time (D-41, D-42).

A job holds no knowledge, and the workers and scripts that use these functions act for the whole
system rather than for one user, so the functions take no access scope. The API checks the
user's scope before it asks for a sync.
"""

from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Repository, SyncJob, SyncJobStatus, SyncReason, SyncStatus

FINISHED_STATUSES = (SyncJobStatus.SUCCEEDED, SyncJobStatus.FAILED)
# The stages of a job whose sync has stored the commit it fetched.
SYNCED_STATUSES = (SyncJobStatus.ANALYZING, SyncJobStatus.INDEXING, SyncJobStatus.SUCCEEDED)


async def create_sync_job(
    session: AsyncSession, repository: Repository, reason: SyncReason
) -> SyncJob:
    """Add a job at the syncing stage; the repository shows as queued until a worker starts it."""
    job = SyncJob(repository_id=repository.id, reason=reason, status=SyncJobStatus.SYNCING)
    session.add(job)
    repository.sync_status = SyncStatus.QUEUED
    await session.flush()
    return job


async def close_replaced_jobs(session: AsyncSession, job: SyncJob) -> None:
    """Close the repository's older jobs that are still waiting for the sync-worker."""
    # Such a job lost its request, because the process that saved it stopped before sending it,
    # or its request comes after this job's, whose sync covers it.
    await session.execute(
        update(SyncJob)
        .where(
            SyncJob.repository_id == job.repository_id,
            SyncJob.id < job.id,
            SyncJob.status == SyncJobStatus.SYNCING,
        )
        .values(
            status=SyncJobStatus.FAILED,
            finished_at=datetime.now(UTC),
            error=f"replaced by sync job {job.id}",
        )
    )


async def close_if_replaced(session: AsyncSession, job: SyncJob) -> bool:
    """Close a job if a newer job of its repository has synced; tell whether it was closed."""
    # The newer job fetched a later commit, whose facts would replace this job's at once. A newer
    # job still syncing does not count, because its sync can fail and leave this commit newest.
    newer_job_id = await session.scalar(
        select(func.max(SyncJob.id)).where(
            SyncJob.repository_id == job.repository_id,
            SyncJob.id > job.id,
            SyncJob.status.in_(SYNCED_STATUSES),
        )
    )
    if newer_job_id is None:
        return False
    job.status = SyncJobStatus.FAILED
    job.finished_at = datetime.now(UTC)
    job.error = f"replaced by sync job {newer_job_id}"
    return True


async def fail_sync_job(session: AsyncSession, sync_job_id: int, error: str) -> None:
    """Close an unfinished job as failed with its error, and show its repository as failed."""
    job = await session.get(SyncJob, sync_job_id)
    # A late copy of an event can fail after its job finished, and an event left in Kafka can
    # name a job of a database that was since rebuilt.
    if job is None or job.status in FINISHED_STATUSES:
        return
    job.status = SyncJobStatus.FAILED
    job.finished_at = datetime.now(UTC)
    job.error = error
    repository = await session.get_one(Repository, job.repository_id)
    repository.sync_status = SyncStatus.FAILED
