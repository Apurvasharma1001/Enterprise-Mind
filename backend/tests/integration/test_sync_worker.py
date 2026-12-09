from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import (
    Issue,
    Milestone,
    Release,
    Repository,
    SyncJob,
    SyncJobStatus,
    SyncReason,
    SyncStatus,
)
from app.db.repositories.repository_links import MAX_REPOSITORY_SIZE_KB
from app.db.repositories.sync_jobs import create_sync_job, fail_sync_job
from app.events.topics import SnapshotReady, SyncRequested, Topic
from app.github.client import GitHubClient
from app.github.cloner import read_head_sha
from app.workers import sync_worker as sync_worker_module
from app.workers.sync_worker import SyncWorker
from tests.git_repositories import clone_url, commit_all, create_repository, write_file
from tests.github_replies import HELLO_WORLD_ID, issue_body, repository_body
from tests.recording_channel import RecordingChannel
from tests.recording_producer import RecordingProducer

pytestmark = pytest.mark.anyio

API_PATH = "/repos/octocat/Hello-World"
FIRST_ETAG = '"v1"'
NEW_ETAG = '"v2"'
# A commit id that no repository in these tests holds.
UNKNOWN_SHA = "0123456789abcdef0123456789abcdef01234567"
GITHUB_LISTS = {
    "languages": {"Shell": 120, "Python": 4_800},
    "issues": [issue_body(1), issue_body(2, is_pull_request=True)],
    "releases": [{"tag_name": "v1.0", "published_at": "2024-03-05T09:00:00Z"}],
    "milestones": [
        {"title": "v1.1", "state": "open", "open_issues": 1, "closed_issues": 0, "due_on": None}
    ],
}


@dataclass
class FakeRepositoryApi:
    """Answers the sync-worker's requests about octocat/Hello-World by path, and keeps them."""

    etag: str = FIRST_ETAG
    status_code: int = 200
    details: object = field(default_factory=lambda: repository_body(default_branch="main"))
    requests: list[httpx.Request] = field(default_factory=list)

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path != API_PATH:
            list_name = request.url.path.removeprefix(f"{API_PATH}/")
            return httpx.Response(200, json=GITHUB_LISTS[list_name])
        # GitHub answers 304 Not Modified to a request that names the ETag its details have now.
        if request.headers.get("If-None-Match") == self.etag:
            return httpx.Response(304)
        return httpx.Response(self.status_code, json=self.details, headers={"etag": self.etag})


@pytest.fixture
async def source(tmp_path: Path) -> Path:
    """A repository on the local disk that git clones in place of octocat/Hello-World."""
    source_path = await create_repository(tmp_path / "source")
    (source_path / "README.md").write_text("# Demo\n")
    write_file(source_path / "data" / "sales.csv", "month,total\n")
    await commit_all(source_path, "first commit")
    return source_path


@pytest.fixture
def github_api() -> FakeRepositoryApi:
    return FakeRepositoryApi()


@pytest.fixture
async def sync_worker(
    session_factory: async_sessionmaker[AsyncSession],
    github_api: FakeRepositoryApi,
    producer: RecordingProducer,
    status_channel: RecordingChannel,
    source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[SyncWorker]:
    # git clones the repository on the local disk instead of the one on github.com.
    monkeypatch.setattr(sync_worker_module, "build_clone_url", lambda reference: clone_url(source))
    transport = httpx.MockTransport(github_api.answer)
    async with GitHubClient("test-token", transport=transport) as github:
        yield SyncWorker(session_factory, github, producer, status_channel, tmp_path / "clones")


@pytest.fixture
async def repository(session: AsyncSession) -> Repository:
    """octocat/Hello-World as linking stored it, with the ETag its details had then."""
    repository = Repository(
        github_id=HELLO_WORLD_ID,
        owner="octocat",
        name="Hello-World",
        url="https://github.com/octocat/Hello-World",
        default_branch="main",
        is_archived=False,
        stars=80,
        size_kb=108,
        etag=FIRST_ETAG,
    )
    session.add(repository)
    await session.commit()
    return repository


async def request_sync_of(session: AsyncSession, repository: Repository) -> SyncRequested:
    """Save a sync job, as request_sync does, and return the request it would send."""
    job = await create_sync_job(session, repository, SyncReason.RESYNC)
    await session.commit()
    return SyncRequested(repository_id=repository.id, sync_job_id=job.id)


async def read_job(session: AsyncSession, sync_job_id: int) -> SyncJob:
    # populate_existing reads the row again instead of the object the session already holds.
    return await session.get_one(SyncJob, sync_job_id, populate_existing=True)


def full_rebuild(request: SyncRequested, head_sha: str) -> tuple[str, SnapshotReady]:
    snapshot = SnapshotReady(
        repository_id=request.repository_id,
        sync_job_id=request.sync_job_id,
        head_sha=head_sha,
        full_rebuild=True,
        changed_paths=[],
        deleted_paths=[],
    )
    return Topic.SNAPSHOT_READY, snapshot


async def test_first_sync_clones_stores_github_facts_and_asks_for_a_full_rebuild(
    session: AsyncSession,
    sync_worker: SyncWorker,
    producer: RecordingProducer,
    repository: Repository,
    source: Path,
    tmp_path: Path,
    status_channel: RecordingChannel,
) -> None:
    request = await request_sync_of(session, repository)

    await sync_worker.handle(request)

    head_sha = await read_head_sha(source)
    assert await read_head_sha(tmp_path / "clones" / str(HELLO_WORLD_ID)) == head_sha
    job = await read_job(session, request.sync_job_id)
    assert (job.status, job.head_sha) == (SyncJobStatus.ANALYZING, head_sha)
    await session.refresh(repository)
    assert repository.sync_status == SyncStatus.SYNCING
    assert repository.languages == ["Python", "Shell"]
    issues = await session.scalars(select(Issue.number).where(Issue.repository_id == repository.id))
    assert sorted(issues) == [1, 2]
    assert list(await session.scalars(select(Release.tag))) == ["v1.0"]
    assert list(await session.scalars(select(Milestone.title))) == ["v1.1"]
    assert producer.sent == [full_rebuild(request, head_sha)]
    # Once when the sync starts and once when GitHub's details are stored.
    assert status_channel.announced == [repository.id, repository.id]


async def test_sync_stores_the_details_github_changed_since_the_last_sync(
    session: AsyncSession,
    sync_worker: SyncWorker,
    github_api: FakeRepositoryApi,
    repository: Repository,
) -> None:
    github_api.etag = NEW_ETAG
    github_api.details = repository_body(default_branch="main", stargazers_count=95)

    await sync_worker.handle(await request_sync_of(session, repository))

    await session.refresh(repository)
    assert (repository.stars, repository.etag) == (95, NEW_ETAG)


async def test_later_sync_lists_the_paths_changed_since_the_last_synced_commit(
    session: AsyncSession,
    sync_worker: SyncWorker,
    producer: RecordingProducer,
    repository: Repository,
    source: Path,
) -> None:
    await sync_worker.handle(await request_sync_of(session, repository))
    # Recording the synced commit is the index-worker's last step (step 5e).
    repository.last_synced_sha = await read_head_sha(source)
    await session.commit()
    (source / "README.md").write_text("# Demo, second version\n")
    (source / "data" / "sales.csv").unlink()
    await commit_all(source, "second commit")
    request = await request_sync_of(session, repository)

    await sync_worker.handle(request)

    snapshot = SnapshotReady(
        repository_id=repository.id,
        sync_job_id=request.sync_job_id,
        head_sha=await read_head_sha(source),
        full_rebuild=False,
        changed_paths=["README.md"],
        deleted_paths=["data/sales.csv"],
    )
    assert producer.sent[-1] == (Topic.SNAPSHOT_READY, snapshot)


async def test_sync_asks_for_a_full_rebuild_when_the_last_synced_commit_is_gone(
    session: AsyncSession,
    sync_worker: SyncWorker,
    producer: RecordingProducer,
    repository: Repository,
    source: Path,
) -> None:
    # A force push followed by git's clean-up removes a commit.
    repository.last_synced_sha = UNKNOWN_SHA
    request = await request_sync_of(session, repository)

    await sync_worker.handle(request)

    assert producer.sent == [full_rebuild(request, await read_head_sha(source))]


async def test_request_delivered_again_sends_the_snapshot_again_without_syncing_again(
    session: AsyncSession,
    sync_worker: SyncWorker,
    github_api: FakeRepositoryApi,
    producer: RecordingProducer,
    repository: Repository,
    source: Path,
) -> None:
    request = await request_sync_of(session, repository)
    await sync_worker.handle(request)
    requests_to_github = len(github_api.requests)

    await sync_worker.handle(request)

    assert len(github_api.requests) == requests_to_github
    assert producer.sent[-1] == full_rebuild(request, await read_head_sha(source))
    assert len(producer.sent) == 2


async def test_request_for_a_job_past_the_analysis_is_skipped(
    session: AsyncSession,
    sync_worker: SyncWorker,
    github_api: FakeRepositoryApi,
    producer: RecordingProducer,
    repository: Repository,
) -> None:
    request = await request_sync_of(session, repository)
    job = await read_job(session, request.sync_job_id)
    job.status = SyncJobStatus.INDEXING
    job.head_sha = UNKNOWN_SHA
    await session.commit()

    await sync_worker.handle(request)

    assert github_api.requests == []
    assert producer.sent == []


async def test_sync_closes_an_older_job_whose_request_was_lost(
    session: AsyncSession, sync_worker: SyncWorker, repository: Repository
) -> None:
    lost_request = await request_sync_of(session, repository)
    request = await request_sync_of(session, repository)

    await sync_worker.handle(request)

    lost_job = await read_job(session, lost_request.sync_job_id)
    replaced = f"replaced by sync job {request.sync_job_id}"
    assert (lost_job.status, lost_job.error) == (SyncJobStatus.FAILED, replaced)
    assert (await read_job(session, request.sync_job_id)).status == SyncJobStatus.ANALYZING


async def test_sync_of_an_older_job_leaves_the_status_to_a_newer_waiting_job(
    session: AsyncSession, sync_worker: SyncWorker, repository: Repository
) -> None:
    request = await request_sync_of(session, repository)
    await request_sync_of(session, repository)

    await sync_worker.handle(request)

    assert (await read_job(session, request.sync_job_id)).status == SyncJobStatus.ANALYZING
    await session.refresh(repository)
    assert repository.sync_status == SyncStatus.QUEUED


@pytest.mark.parametrize(
    ("status_code", "details", "error"),
    [
        (404, {"message": "Not Found"}, "GitHub has no public repository at octocat/Hello-World"),
        (
            200,
            repository_body(default_branch="main", id=HELLO_WORLD_ID + 1),
            "GitHub now has a different repository at octocat/Hello-World",
        ),
        (
            200,
            repository_body(default_branch="main", size=MAX_REPOSITORY_SIZE_KB + 1),
            "octocat/Hello-World is larger than the 300 MB limit",
        ),
    ],
    ids=["gone", "replaced", "too large"],
)
async def test_repository_that_can_no_longer_be_synced_fails_its_job_at_once(
    session: AsyncSession,
    sync_worker: SyncWorker,
    github_api: FakeRepositoryApi,
    producer: RecordingProducer,
    repository: Repository,
    tmp_path: Path,
    status_code: int,
    details: object,
    error: str,
    status_channel: RecordingChannel,
) -> None:
    github_api.etag = NEW_ETAG
    github_api.status_code = status_code
    github_api.details = details
    request = await request_sync_of(session, repository)

    await sync_worker.handle(request)

    job = await read_job(session, request.sync_job_id)
    assert (job.status, job.error) == (SyncJobStatus.FAILED, error)
    assert job.finished_at is not None
    await session.refresh(repository)
    assert repository.sync_status == SyncStatus.FAILED
    assert producer.sent == []
    assert not (tmp_path / "clones").exists()
    # Once when the sync starts and once when it fails.
    assert status_channel.announced == [repository.id, repository.id]


async def test_failure_handler_closes_the_job_and_shows_the_repository_failed(
    session: AsyncSession,
    sync_worker: SyncWorker,
    repository: Repository,
    status_channel: RecordingChannel,
) -> None:
    request = await request_sync_of(session, repository)

    await sync_worker.handle_failure(request, "GitCommandFailed: git fetch failed")

    job = await read_job(session, request.sync_job_id)
    assert (job.status, job.error) == (SyncJobStatus.FAILED, "GitCommandFailed: git fetch failed")
    await session.refresh(repository)
    assert repository.sync_status == SyncStatus.FAILED
    assert status_channel.announced == [repository.id]


async def test_failure_of_an_older_job_leaves_the_status_to_a_newer_job(
    session: AsyncSession, sync_worker: SyncWorker, repository: Repository
) -> None:
    request = await request_sync_of(session, repository)
    await request_sync_of(session, repository)

    await sync_worker.handle_failure(request, "GitCommandFailed: git fetch failed")

    assert (await read_job(session, request.sync_job_id)).status == SyncJobStatus.FAILED
    await session.refresh(repository)
    assert repository.sync_status == SyncStatus.QUEUED


async def test_new_job_shows_queued_over_a_status_saved_after_the_repository_was_read(
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    repository: Repository,
) -> None:
    first_request = await request_sync_of(session, repository)
    # A worker fails the first job after the test's session read the repository as queued.
    async with session_factory() as worker_session:
        error = "GitCommandFailed: git fetch failed"
        await fail_sync_job(worker_session, first_request.sync_job_id, error)
        await worker_session.commit()

    await request_sync_of(session, repository)

    stored_status = await session.scalar(
        select(Repository.sync_status).where(Repository.id == repository.id)
    )
    assert stored_status == SyncStatus.QUEUED


async def test_failure_handler_leaves_a_finished_job_as_it_was(
    session: AsyncSession, sync_worker: SyncWorker, repository: Repository
) -> None:
    request = await request_sync_of(session, repository)
    job = await read_job(session, request.sync_job_id)
    job.status = SyncJobStatus.SUCCEEDED
    await session.commit()

    await sync_worker.handle_failure(request, "RuntimeError: a late copy of the request failed")

    job = await read_job(session, request.sync_job_id)
    assert (job.status, job.error) == (SyncJobStatus.SUCCEEDED, None)
