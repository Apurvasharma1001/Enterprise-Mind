from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import (
    ReadmeChecklistItem,
    Repository,
    RepositoryContributor,
    RepositoryDataset,
    RepositoryFile,
    RepositoryTechnology,
    SyncJob,
    SyncJobStatus,
    SyncReason,
    SyncStatus,
    Technology,
    User,
)
from app.events.topics import AnalysisReady, SnapshotReady, Topic
from app.github.cloner import clone_repository, fetch_branch, read_head_sha
from app.workers.analysis_worker import AnalysisWorker
from tests.git_repositories import clone_url, commit_all, create_repository, write_file
from tests.github_replies import HELLO_WORLD_ID
from tests.recording_channel import RecordingChannel
from tests.recording_producer import RecordingProducer

pytestmark = pytest.mark.anyio

# The demo seed registers Rohan's work address as his commit email.
ROHAN = "Rohan Das <rohan.das@technova.test>"
# A commit id that no repository in these tests holds.
UNKNOWN_SHA = "0123456789abcdef0123456789abcdef01234567"


@pytest.fixture
async def source(tmp_path: Path) -> Path:
    """A repository on the local disk that stands in for octocat/Hello-World, with one commit."""
    source_path = await create_repository(tmp_path / "source")
    write_file(source_path / "requirements.txt", "fastapi==0.115.0\n")
    write_file(source_path / "README.md", "- [x] Monthly report\n- [ ] Yearly report\n")
    write_file(source_path / "data" / "sales.csv", "month,total\n")
    await commit_all(source_path, "first commit", "--author", ROHAN)
    return source_path


@pytest.fixture
def analysis_worker(
    session_factory: async_sessionmaker[AsyncSession],
    producer: RecordingProducer,
    status_channel: RecordingChannel,
    tmp_path: Path,
) -> AnalysisWorker:
    return AnalysisWorker(session_factory, producer, status_channel, tmp_path / "clones")


@pytest.fixture
async def clone_path(source: Path, tmp_path: Path) -> Path:
    """The clone that the sync-worker made of the source repository."""
    clone_path = tmp_path / "clones" / str(HELLO_WORLD_ID)
    await clone_repository(clone_url(source), clone_path)
    return clone_path


@pytest.fixture
async def repository(session: AsyncSession) -> Repository:
    """octocat/Hello-World as the sync-worker left it, with GitHub's languages."""
    repository = Repository(
        github_id=HELLO_WORLD_ID,
        owner="octocat",
        name="Hello-World",
        url="https://github.com/octocat/Hello-World",
        default_branch="main",
        is_archived=False,
        stars=80,
        size_kb=108,
        languages=["Python"],
        sync_status=SyncStatus.SYNCING,
    )
    session.add(repository)
    await session.commit()
    return repository


async def save_job(
    session: AsyncSession,
    repository: Repository,
    status: SyncJobStatus,
    head_sha: str | None = None,
) -> SyncJob:
    job = SyncJob(
        repository_id=repository.id, reason=SyncReason.RESYNC, status=status, head_sha=head_sha
    )
    session.add(job)
    await session.commit()
    return job


async def save_synced_job(
    session: AsyncSession,
    repository: Repository,
    head_sha: str,
    status: SyncJobStatus = SyncJobStatus.ANALYZING,
) -> SnapshotReady:
    """Save a job that the sync-worker synced, at the given stage, and return its snapshot."""
    job = await save_job(session, repository, status, head_sha)
    return SnapshotReady(repository_id=repository.id, sync_job_id=job.id, head_sha=head_sha)


async def read_job(session: AsyncSession, sync_job_id: int) -> SyncJob:
    # populate_existing reads the row again instead of the object the session already holds.
    return await session.get_one(SyncJob, sync_job_id, populate_existing=True)


async def read_file_paths(session: AsyncSession) -> list[str]:
    return sorted(await session.scalars(select(RepositoryFile.path)))


def analysis_ready(snapshot: SnapshotReady) -> tuple[str, AnalysisReady]:
    event = AnalysisReady(
        repository_id=snapshot.repository_id,
        sync_job_id=snapshot.sync_job_id,
        head_sha=snapshot.head_sha,
    )
    return Topic.ANALYSIS_READY, event


async def test_analysis_stores_the_facts_links_contributors_and_moves_the_job_on(
    session: AsyncSession,
    analysis_worker: AnalysisWorker,
    producer: RecordingProducer,
    repository: Repository,
    clone_path: Path,
    demo_users: dict[str, User],
    status_channel: RecordingChannel,
) -> None:
    snapshot = await save_synced_job(session, repository, await read_head_sha(clone_path))

    await analysis_worker.handle(snapshot)

    assert await read_file_paths(session) == ["README.md", "data/sales.csv", "requirements.txt"]
    technologies = await session.scalars(select(Technology.name).join(RepositoryTechnology))
    assert sorted(technologies) == ["FastAPI", "Python"]
    datasets = await session.scalars(select(RepositoryDataset.evidence_path))
    assert list(datasets) == ["data/sales.csv"]
    contributors = await session.execute(
        select(RepositoryContributor.git_email, RepositoryContributor.user_id)
    )
    assert contributors.all() == [("rohan.das@technova.test", demo_users["Rohan"].id)]
    checklist_items = await session.execute(
        select(ReadmeChecklistItem.text, ReadmeChecklistItem.is_done).order_by(
            ReadmeChecklistItem.line
        )
    )
    assert checklist_items.all() == [("Monthly report", True), ("Yearly report", False)]
    assert (await read_job(session, snapshot.sync_job_id)).status == SyncJobStatus.INDEXING
    assert producer.sent == [analysis_ready(snapshot)]
    # The repository shows the same until the index-worker finishes the job.
    assert status_channel.announced == []


async def test_job_is_analysed_at_its_own_commit_while_a_newer_job_is_still_syncing(
    session: AsyncSession,
    analysis_worker: AnalysisWorker,
    repository: Repository,
    source: Path,
    clone_path: Path,
) -> None:
    # The clone's files stay at the first commit; the sync-worker only fetches.
    write_file(source / "report.py", "print('monthly report')\n")
    await commit_all(source, "add the report")
    snapshot = await save_synced_job(session, repository, await fetch_branch(clone_path, "main"))
    (source / "requirements.txt").unlink()
    await commit_all(source, "remove the requirements")
    # The newer job's sync has fetched its commit but not stored it yet.
    await fetch_branch(clone_path, "main")
    await save_job(session, repository, SyncJobStatus.SYNCING)

    await analysis_worker.handle(snapshot)

    assert await read_file_paths(session) == [
        "README.md",
        "data/sales.csv",
        "report.py",
        "requirements.txt",
    ]
    assert (await read_job(session, snapshot.sync_job_id)).status == SyncJobStatus.INDEXING


async def test_later_analysis_replaces_the_facts_of_the_earlier_one(
    session: AsyncSession,
    analysis_worker: AnalysisWorker,
    repository: Repository,
    source: Path,
    clone_path: Path,
) -> None:
    first_sha = await read_head_sha(clone_path)
    await analysis_worker.handle(await save_synced_job(session, repository, first_sha))
    (source / "data" / "sales.csv").unlink()
    await commit_all(source, "remove the sales data")
    snapshot = await save_synced_job(session, repository, await fetch_branch(clone_path, "main"))

    await analysis_worker.handle(snapshot)

    assert await read_file_paths(session) == ["README.md", "requirements.txt"]
    assert list(await session.scalars(select(RepositoryDataset.evidence_path))) == []


@pytest.mark.parametrize(
    "newer_status", [SyncJobStatus.ANALYZING, SyncJobStatus.INDEXING, SyncJobStatus.SUCCEEDED]
)
async def test_job_replaced_by_a_newer_synced_job_is_closed_without_analysis(
    session: AsyncSession,
    analysis_worker: AnalysisWorker,
    producer: RecordingProducer,
    repository: Repository,
    clone_path: Path,
    newer_status: SyncJobStatus,
    status_channel: RecordingChannel,
) -> None:
    head_sha = await read_head_sha(clone_path)
    snapshot = await save_synced_job(session, repository, head_sha)
    newer_job = await save_job(session, repository, newer_status, head_sha)

    await analysis_worker.handle(snapshot)

    job = await read_job(session, snapshot.sync_job_id)
    replaced = f"replaced by sync job {newer_job.id}"
    assert (job.status, job.error) == (SyncJobStatus.FAILED, replaced)
    assert job.finished_at is not None
    # The newer job is running, so the repository does not show as failed.
    await session.refresh(repository)
    assert repository.sync_status == SyncStatus.SYNCING
    assert await read_file_paths(session) == []
    assert producer.sent == []
    assert status_channel.announced == []


async def test_snapshot_delivered_again_sends_the_event_again_without_analysing_again(
    session: AsyncSession,
    analysis_worker: AnalysisWorker,
    producer: RecordingProducer,
    repository: Repository,
) -> None:
    # The facts were stored, but the worker stopped before Kafka took the event. There is no
    # clone, so analysing again would fail the job.
    snapshot = await save_synced_job(session, repository, UNKNOWN_SHA, SyncJobStatus.INDEXING)

    await analysis_worker.handle(snapshot)

    assert (await read_job(session, snapshot.sync_job_id)).status == SyncJobStatus.INDEXING
    assert producer.sent == [analysis_ready(snapshot)]


async def test_snapshot_of_a_finished_job_is_skipped(
    session: AsyncSession,
    analysis_worker: AnalysisWorker,
    producer: RecordingProducer,
    repository: Repository,
    clone_path: Path,
) -> None:
    head_sha = await read_head_sha(clone_path)
    snapshot = await save_synced_job(session, repository, head_sha, SyncJobStatus.SUCCEEDED)

    await analysis_worker.handle(snapshot)

    assert await read_file_paths(session) == []
    assert producer.sent == []


async def test_job_whose_commit_is_not_in_the_clone_fails_at_once(
    session: AsyncSession,
    analysis_worker: AnalysisWorker,
    producer: RecordingProducer,
    repository: Repository,
    clone_path: Path,
    status_channel: RecordingChannel,
) -> None:
    # A force push followed by git's clean-up removes a commit.
    snapshot = await save_synced_job(session, repository, UNKNOWN_SHA)

    await analysis_worker.handle(snapshot)

    job = await read_job(session, snapshot.sync_job_id)
    error = f"the clone does not hold commit {UNKNOWN_SHA}; request a sync again"
    assert (job.status, job.error) == (SyncJobStatus.FAILED, error)
    await session.refresh(repository)
    assert repository.sync_status == SyncStatus.FAILED
    assert producer.sent == []
    assert status_channel.announced == [repository.id]


async def test_older_job_whose_commit_is_missing_leaves_the_status_to_a_newer_job(
    session: AsyncSession,
    analysis_worker: AnalysisWorker,
    repository: Repository,
    clone_path: Path,
) -> None:
    snapshot = await save_synced_job(session, repository, UNKNOWN_SHA)
    await save_job(session, repository, SyncJobStatus.SYNCING)

    await analysis_worker.handle(snapshot)

    assert (await read_job(session, snapshot.sync_job_id)).status == SyncJobStatus.FAILED
    await session.refresh(repository)
    assert repository.sync_status == SyncStatus.SYNCING


async def test_job_fails_at_once_when_the_clone_is_missing(
    session: AsyncSession,
    analysis_worker: AnalysisWorker,
    repository: Repository,
    source: Path,
) -> None:
    head_sha = await read_head_sha(source)
    snapshot = await save_synced_job(session, repository, head_sha)

    await analysis_worker.handle(snapshot)

    job = await read_job(session, snapshot.sync_job_id)
    error = f"the clone does not hold commit {head_sha}; request a sync again"
    assert (job.status, job.error) == (SyncJobStatus.FAILED, error)


async def test_failure_handler_closes_the_job_and_shows_the_repository_failed(
    session: AsyncSession,
    analysis_worker: AnalysisWorker,
    repository: Repository,
    status_channel: RecordingChannel,
) -> None:
    snapshot = await save_synced_job(session, repository, UNKNOWN_SHA)
    error = "GitCommandFailed: git checkout failed"

    await analysis_worker.handle_failure(snapshot, error)

    job = await read_job(session, snapshot.sync_job_id)
    assert (job.status, job.error) == (SyncJobStatus.FAILED, error)
    await session.refresh(repository)
    assert repository.sync_status == SyncStatus.FAILED
    assert status_channel.announced == [repository.id]
