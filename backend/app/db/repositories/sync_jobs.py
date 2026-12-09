"""Sync jobs, which take a repository through the workers one stage at a time (D-41 to D-44).

A job holds no knowledge, and the workers and scripts that use these functions act for the whole
system rather than for one user, so the functions take no access scope. The API checks the
user's scope before it asks for a sync.
"""

from datetime import UTC, datetime

from sqlalchemy import exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.db.models import Repository, SyncJob, SyncJobStatus, SyncReason, SyncStatus

FINISHED_STATUSES = (SyncJobStatus.SUCCEEDED, SyncJobStatus.FAILED)
# The stages a job goes through in this order; it can fail at any of them.
STAGES = (
    SyncJobStatus.SYNCING,
    SyncJobStatus.ANALYZING,
    SyncJobStatus.INDEXING,
    SyncJobStatus.SUCCEEDED,
)


async def create_sync_job(
    session: AsyncSession, repository: Repository, reason: SyncReason
) -> SyncJob:
    """Add a job at the syncing stage; the repository shows as queued until a worker starts it."""
    job = SyncJob(repository_id=repository.id, reason=reason, status=SyncJobStatus.SYNCING)
    session.add(job)
    repository.sync_status = SyncStatus.QUEUED
    # SQLAlchemy writes a column only when its value changed since it was read. Writing it every
    # time makes this wait for a worker holding the row's lock, then replace its change (D-44).
    flag_modified(repository, "sync_status")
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
    """Close a job that a newer job of its repository has caught up with; tell whether it did."""
    # A newer job at this job's stage or later holds a later commit, whose facts replace this
    # job's now or once it is analysed. A newer job at an earlier stage does not count: it can
    # still fail, which would leave this job's commit the newest.
    stage_or_later = STAGES[STAGES.index(job.status) :]
    newer_job_id = await session.scalar(
        select(func.max(SyncJob.id)).where(
            SyncJob.repository_id == job.repository_id,
            SyncJob.id > job.id,
            SyncJob.status.in_(stage_or_later),
        )
    )
    if newer_job_id is None:
        return False
    job.status = SyncJobStatus.FAILED
    job.finished_at = datetime.now(UTC)
    job.error = f"replaced by sync job {newer_job_id}"
    return True


async def update_repository_status(session: AsyncSession, job: SyncJob, status: SyncStatus) -> None:
    """Show the status a job reached on its repository, if every newer job of it has failed.

    A newer job that is waiting, running or has succeeded says more about the repository (D-44).
    """
    # Locking the row orders this with a job being saved for the repository at the same moment:
    # either that job is saved first and the check below sees it, or it is saved afterwards and
    # its queued status replaces this one.
    repository = await session.get_one(Repository, job.repository_id, with_for_update=True)
    has_newer_job = await session.scalar(
        select(
            exists().where(
                SyncJob.repository_id == job.repository_id,
                SyncJob.id > job.id,
                SyncJob.status != SyncJobStatus.FAILED,
            )
        )
    )
    if not has_newer_job:
        repository.sync_status = status


async def fail_sync_job(session: AsyncSession, sync_job_id: int, error: str) -> None:
    """Close an unfinished job as failed with its error.

    Its repository shows the failure too, if every newer job of the repository has failed.
    """
    job = await session.get(SyncJob, sync_job_id)
    # A late copy of an event can fail after its job finished, and an event left in Kafka can
    # name a job of a database that was since rebuilt.
    if job is None or job.status in FINISHED_STATUSES:
        return
    job.status = SyncJobStatus.FAILED
    job.finished_at = datetime.now(UTC)
    job.error = error
    await update_repository_status(session, job, SyncStatus.FAILED)
