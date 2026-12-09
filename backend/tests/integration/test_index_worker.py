from collections.abc import Callable

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import Project, Repository, SyncJob, SyncJobStatus, SyncReason, SyncStatus, User
from app.events.topics import AnalysisReady, KnowledgeUpdated, Topic
from app.workers.index_worker import IndexWorker
from tests.github_replies import HELLO_WORLD_ID, FakeGitHub
from tests.recording_channel import RecordingChannel
from tests.recording_producer import RecordingProducer

pytestmark = pytest.mark.anyio

AuthHeader = Callable[[User], dict[str, str]]

# Commits that the jobs name; the index-worker never reads a clone.
FIRST_SHA = "1111111111111111111111111111111111111111"
SECOND_SHA = "2222222222222222222222222222222222222222"


@pytest.fixture
def index_worker(
    session_factory: async_sessionmaker[AsyncSession],
    producer: RecordingProducer,
    status_channel: RecordingChannel,
) -> IndexWorker:
    return IndexWorker(session_factory, producer, status_channel)


@pytest.fixture
async def repository(session: AsyncSession) -> Repository:
    """octocat/Hello-World during its first sync."""
    repository = Repository(
        github_id=HELLO_WORLD_ID,
        owner="octocat",
        name="Hello-World",
        url="https://github.com/octocat/Hello-World",
        default_branch="main",
        is_archived=False,
        stars=80,
        size_kb=108,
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


async def save_analysed_job(
    session: AsyncSession,
    repository: Repository,
    status: SyncJobStatus = SyncJobStatus.INDEXING,
) -> AnalysisReady:
    """Save a job that the analysis-worker analysed, at the given stage, and return its event."""
    job = await save_job(session, repository, status, FIRST_SHA)
    return AnalysisReady(repository_id=repository.id, sync_job_id=job.id, head_sha=FIRST_SHA)


async def read_job(session: AsyncSession, sync_job_id: int) -> SyncJob:
    # populate_existing reads the row again instead of the object the session already holds.
    return await session.get_one(SyncJob, sync_job_id, populate_existing=True)


def knowledge_updated(ready: AnalysisReady) -> tuple[str, KnowledgeUpdated]:
    event = KnowledgeUpdated(
        repository_id=ready.repository_id, sync_job_id=ready.sync_job_id, head_sha=ready.head_sha
    )
    return Topic.KNOWLEDGE_UPDATED, event


async def test_finished_job_records_its_commit_and_shows_the_repository_indexed(
    session: AsyncSession,
    index_worker: IndexWorker,
    producer: RecordingProducer,
    repository: Repository,
    status_channel: RecordingChannel,
) -> None:
    ready = await save_analysed_job(session, repository)

    await index_worker.handle(ready)

    job = await read_job(session, ready.sync_job_id)
    assert job.status == SyncJobStatus.SUCCEEDED
    assert job.finished_at is not None
    await session.refresh(repository)
    assert (repository.sync_status, repository.last_synced_sha) == (SyncStatus.INDEXED, FIRST_SHA)
    assert repository.last_synced_at == job.finished_at
    assert producer.sent == [knowledge_updated(ready)]
    assert status_channel.announced == [repository.id]


@pytest.mark.parametrize(
    ("newer_status", "newer_sha"),
    [(SyncJobStatus.SYNCING, None), (SyncJobStatus.ANALYZING, SECOND_SHA)],
    ids=["waiting", "analysing"],
)
async def test_older_job_records_its_commit_but_leaves_the_status_to_a_newer_job(
    session: AsyncSession,
    index_worker: IndexWorker,
    producer: RecordingProducer,
    repository: Repository,
    newer_status: SyncJobStatus,
    newer_sha: str | None,
) -> None:
    ready = await save_analysed_job(session, repository)
    await save_job(session, repository, newer_status, newer_sha)

    await index_worker.handle(ready)

    assert (await read_job(session, ready.sync_job_id)).status == SyncJobStatus.SUCCEEDED
    await session.refresh(repository)
    assert (repository.sync_status, repository.last_synced_sha) == (SyncStatus.SYNCING, FIRST_SHA)
    assert producer.sent == [knowledge_updated(ready)]


async def test_older_job_finishing_after_a_newer_job_failed_shows_the_repository_indexed(
    session: AsyncSession, index_worker: IndexWorker, repository: Repository
) -> None:
    ready = await save_analysed_job(session, repository)
    await save_job(session, repository, SyncJobStatus.FAILED)
    repository.sync_status = SyncStatus.FAILED
    await session.commit()

    await index_worker.handle(ready)

    await session.refresh(repository)
    assert repository.sync_status == SyncStatus.INDEXED


@pytest.mark.parametrize("newer_status", [SyncJobStatus.INDEXING, SyncJobStatus.SUCCEEDED])
async def test_job_replaced_by_a_newer_job_with_stored_facts_is_closed_without_finishing(
    session: AsyncSession,
    index_worker: IndexWorker,
    producer: RecordingProducer,
    repository: Repository,
    newer_status: SyncJobStatus,
    status_channel: RecordingChannel,
) -> None:
    ready = await save_analysed_job(session, repository)
    newer_job = await save_job(session, repository, newer_status, SECOND_SHA)

    await index_worker.handle(ready)

    job = await read_job(session, ready.sync_job_id)
    replaced = f"replaced by sync job {newer_job.id}"
    assert (job.status, job.error) == (SyncJobStatus.FAILED, replaced)
    # The stored facts are the newer commit's, so the repository is left to the newer job.
    await session.refresh(repository)
    assert (repository.sync_status, repository.last_synced_sha) == (SyncStatus.SYNCING, None)
    assert producer.sent == []
    assert status_channel.announced == []


async def test_event_delivered_again_sends_its_event_again_without_finishing_again(
    session: AsyncSession,
    index_worker: IndexWorker,
    producer: RecordingProducer,
    repository: Repository,
) -> None:
    # The job was finished, but the worker stopped before Kafka took knowledge.updated.
    ready = await save_analysed_job(session, repository, SyncJobStatus.SUCCEEDED)

    await index_worker.handle(ready)

    await session.refresh(repository)
    assert repository.last_synced_sha is None
    assert producer.sent == [knowledge_updated(ready)]


async def test_event_of_a_failed_job_is_skipped(
    session: AsyncSession,
    index_worker: IndexWorker,
    producer: RecordingProducer,
    repository: Repository,
) -> None:
    ready = await save_analysed_job(session, repository, SyncJobStatus.FAILED)

    await index_worker.handle(ready)

    assert (await read_job(session, ready.sync_job_id)).status == SyncJobStatus.FAILED
    assert producer.sent == []


async def test_failure_handler_closes_the_job_and_shows_the_repository_failed(
    session: AsyncSession,
    index_worker: IndexWorker,
    repository: Repository,
    status_channel: RecordingChannel,
) -> None:
    ready = await save_analysed_job(session, repository)
    error = "OperationalError: the database closed the connection"

    await index_worker.handle_failure(ready, error)

    job = await read_job(session, ready.sync_job_id)
    assert (job.status, job.error) == (SyncJobStatus.FAILED, error)
    await session.refresh(repository)
    assert repository.sync_status == SyncStatus.FAILED
    assert status_channel.announced == [repository.id]


async def test_failure_of_an_older_job_leaves_the_status_to_a_newer_job(
    session: AsyncSession, index_worker: IndexWorker, repository: Repository
) -> None:
    ready = await save_analysed_job(session, repository)
    await save_job(session, repository, SyncJobStatus.SYNCING)

    await index_worker.handle_failure(ready, "OperationalError: the database closed the connection")

    assert (await read_job(session, ready.sync_job_id)).status == SyncJobStatus.FAILED
    await session.refresh(repository)
    assert repository.sync_status == SyncStatus.SYNCING


async def test_repository_list_shows_the_commit_and_time_of_the_last_sync(
    client: AsyncClient,
    session: AsyncSession,
    index_worker: IndexWorker,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
    fake_github: FakeGitHub,
) -> None:
    url = f"/api/projects/{demo_projects['Deploy Pipeline'].id}/repositories"
    headers = auth_header(demo_users["Rohan"])
    linked = await client.post(
        url, json={"url": "https://github.com/octocat/Hello-World"}, headers=headers
    )
    # The sync-worker and the analysis-worker took the link's job to the indexing stage.
    job = (await session.scalars(select(SyncJob))).one()
    job.status = SyncJobStatus.INDEXING
    job.head_sha = FIRST_SHA
    await session.commit()
    ready = AnalysisReady(repository_id=linked.json()["id"], sync_job_id=job.id, head_sha=FIRST_SHA)

    await index_worker.handle(ready)

    # The app's requests use the test's session, which still holds the repository as the link
    # saved it. Expiring it makes the list read the row that the worker wrote.
    session.expire_all()
    listed = (await client.get(url, headers=headers)).json()
    assert (listed[0]["sync_status"], listed[0]["last_synced_sha"]) == ("indexed", FIRST_SHA)
    assert listed[0]["last_synced_at"] is not None
