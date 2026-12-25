from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from httpx import AsyncClient
from neo4j import AsyncDriver
from neo4j.exceptions import ServiceUnavailable
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analysis.chunker import chunk_files
from app.analysis.file_inventory import InventoryFile
from app.db.models import Project, Repository, SyncJob, SyncJobStatus, SyncReason, SyncStatus, User
from app.events.topics import AnalysisReady, KnowledgeUpdated, Topic
from app.github.cloner import read_head_sha
from app.knowledge.postgres_writer import replace_files
from app.knowledge.vector_writer import ChunkIndex
from app.retrieval.model_service_client import ModelServiceFailed
from app.workers.index_worker import IndexWorker
from tests.fake_model_service import FakeModelService
from tests.git_repositories import commit_all, create_repository, write_file
from tests.github_replies import HELLO_WORLD_ID, FakeGitHub
from tests.graph_reads import read_connections
from tests.index_reads import read_payloads, read_texts
from tests.recording_channel import RecordingChannel
from tests.recording_producer import RecordingProducer

pytestmark = pytest.mark.anyio

AuthHeader = Callable[[User], dict[str, str]]

# Commits that the clone does not hold, for jobs that have no files to read or must not read them.
FIRST_SHA = "1111111111111111111111111111111111111111"
SECOND_SHA = "2222222222222222222222222222222222222222"


@pytest.fixture
async def clone_path(tmp_path: Path) -> Path:
    """The repository's clone, with one commit of a README and a module."""
    clone_path = await create_repository(tmp_path / "clones" / str(HELLO_WORLD_ID))
    write_file(clone_path / "README.md", "# Shop\n")
    write_file(clone_path / "shop" / "cart.py", "def add(cart): ...\n")
    await commit_all(clone_path, "first commit")
    return clone_path


@pytest.fixture
def index_worker(
    session_factory: async_sessionmaker[AsyncSession],
    producer: RecordingProducer,
    status_channel: RecordingChannel,
    chunk_index: ChunkIndex,
    graph: AsyncDriver,
    clone_path: Path,
) -> IndexWorker:
    return IndexWorker(
        session_factory, producer, status_channel, chunk_index, graph, clone_path.parent
    )


@pytest.fixture
async def repository(session: AsyncSession) -> Repository:
    """octocat/Hello-World during its first sync."""
    return await save_repository(session, HELLO_WORLD_ID, "Hello-World")


async def save_repository(session: AsyncSession, github_id: int, name: str) -> Repository:
    repository = Repository(
        github_id=github_id,
        owner="octocat",
        name=name,
        url=f"https://github.com/octocat/{name}",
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
    head_sha: str = FIRST_SHA,
) -> AnalysisReady:
    """Save a job that the analysis-worker analysed, at the given stage, and return its event."""
    job = await save_job(session, repository, status, head_sha)
    return AnalysisReady(repository_id=repository.id, sync_job_id=job.id, head_sha=head_sha)


async def save_files(session: AsyncSession, repository: Repository, paths: list[str]) -> None:
    """Store the paths as the repository's file inventory, as the analysis-worker does."""
    files = [InventoryFile(path, None, 0, None, None) for path in paths]
    await replace_files(session, repository.id, files)
    await session.commit()


async def read_job(session: AsyncSession, sync_job_id: int) -> SyncJob:
    # populate_existing reads the row again instead of the object the session already holds.
    return await session.get_one(SyncJob, sync_job_id, populate_existing=True)


def knowledge_updated(ready: AnalysisReady, chunk_count: int = 0) -> tuple[str, KnowledgeUpdated]:
    event = KnowledgeUpdated(
        repository_id=ready.repository_id,
        sync_job_id=ready.sync_job_id,
        head_sha=ready.head_sha,
        chunk_count=chunk_count,
    )
    return Topic.KNOWLEDGE_UPDATED, event


async def test_job_indexes_the_files_as_they_are_in_its_own_commit(
    session: AsyncSession,
    index_worker: IndexWorker,
    producer: RecordingProducer,
    repository: Repository,
    clone_path: Path,
    chunk_index: ChunkIndex,
) -> None:
    head_sha = await read_head_sha(clone_path)
    await save_files(session, repository, ["README.md", "shop/cart.py"])
    other_repository = await save_repository(session, HELLO_WORLD_ID + 1, "Spoon-Knife")
    await save_files(session, other_repository, ["index.html"])
    ready = await save_analysed_job(session, repository, head_sha=head_sha)
    # Meanwhile the analysis-worker has checked out the commit of a newer job.
    write_file(clone_path / "README.md", "# Shop, second version\n")
    await commit_all(clone_path, "second commit")

    await index_worker.handle(ready)

    assert await read_texts(chunk_index) == ["# Shop", "def add(cart): ..."]
    assert producer.sent == [knowledge_updated(ready, chunk_count=2)]


async def test_next_job_embeds_only_new_text_and_drops_the_chunks_of_deleted_files(
    session: AsyncSession,
    index_worker: IndexWorker,
    producer: RecordingProducer,
    repository: Repository,
    clone_path: Path,
    chunk_index: ChunkIndex,
    model_service: FakeModelService,
) -> None:
    first_sha = await read_head_sha(clone_path)
    await save_files(session, repository, ["README.md", "shop/cart.py"])
    await index_worker.handle(await save_analysed_job(session, repository, head_sha=first_sha))
    model_service.embedded_texts.clear()
    write_file(clone_path / "docs" / "prices.md", "# Prices\n")
    (clone_path / "shop" / "cart.py").unlink()
    await commit_all(clone_path, "second commit")
    second_sha = await read_head_sha(clone_path)
    await save_files(session, repository, ["README.md", "docs/prices.md"])

    ready = await save_analysed_job(session, repository, head_sha=second_sha)
    await index_worker.handle(ready)

    assert model_service.embedded_texts == ["octocat/Hello-World docs/prices.md\nPrices\n# Prices"]
    commit_of_text = {
        payload["text"]: payload["commit_sha"] for payload in await read_payloads(chunk_index)
    }
    assert commit_of_text == {"# Shop": first_sha, "# Prices": second_sha}
    assert producer.sent[-1] == knowledge_updated(ready, chunk_count=2)


async def test_job_overtaken_while_its_text_is_embedded_is_closed_without_finishing(
    session: AsyncSession,
    index_worker: IndexWorker,
    producer: RecordingProducer,
    repository: Repository,
    clone_path: Path,
    model_service: FakeModelService,
) -> None:
    await save_files(session, repository, ["README.md"])
    head_sha = await read_head_sha(clone_path)
    ready = await save_analysed_job(session, repository, head_sha=head_sha)

    async def store_facts_of_a_newer_job() -> None:
        await save_job(session, repository, SyncJobStatus.INDEXING, SECOND_SHA)

    model_service.before_answer = store_facts_of_a_newer_job

    await index_worker.handle(ready)

    job = await read_job(session, ready.sync_job_id)
    assert job.status == SyncJobStatus.FAILED
    assert job.error is not None and job.error.startswith("replaced by sync job")
    await session.refresh(repository)
    assert repository.last_synced_sha is None
    assert producer.sent == []


async def test_job_can_be_tried_again_after_the_model_service_failed(
    session: AsyncSession,
    index_worker: IndexWorker,
    producer: RecordingProducer,
    repository: Repository,
    clone_path: Path,
    model_service: FakeModelService,
) -> None:
    await save_files(session, repository, ["README.md"])
    head_sha = await read_head_sha(clone_path)
    ready = await save_analysed_job(session, repository, head_sha=head_sha)
    model_service.requests_until_failure = 0
    with pytest.raises(ModelServiceFailed):
        await index_worker.handle(ready)
    assert (await read_job(session, ready.sync_job_id)).status == SyncJobStatus.INDEXING
    assert producer.sent == []

    model_service.requests_until_failure = None
    await index_worker.handle(ready)

    assert (await read_job(session, ready.sync_job_id)).status == SyncJobStatus.SUCCEEDED
    assert producer.sent == [knowledge_updated(ready, chunk_count=1)]


async def test_job_copies_what_was_found_in_its_repository_into_the_graph(
    session: AsyncSession,
    index_worker: IndexWorker,
    repository: Repository,
    clone_path: Path,
    graph: AsyncDriver,
) -> None:
    head_sha = await read_head_sha(clone_path)
    await save_files(session, repository, ["README.md", "shop/cart.py"])
    other_repository = await save_repository(session, HELLO_WORLD_ID + 1, "Spoon-Knife")
    await save_files(session, other_repository, ["index.html"])

    await index_worker.handle(await save_analysed_job(session, repository, head_sha=head_sha))

    assert await read_connections(graph) == [
        ("octocat/Hello-World", "CONTAINS", "README.md"),
        ("octocat/Hello-World", "CONTAINS", "shop/cart.py"),
    ]


async def test_job_can_be_tried_again_after_neo4j_did_not_answer(
    session: AsyncSession,
    index_worker: IndexWorker,
    producer: RecordingProducer,
    repository: Repository,
    unreachable_graph: AsyncDriver,
) -> None:
    ready = await save_analysed_job(session, repository)
    with pytest.raises(ServiceUnavailable):
        await replace(index_worker, graph=unreachable_graph).handle(ready)
    assert (await read_job(session, ready.sync_job_id)).status == SyncJobStatus.INDEXING
    assert producer.sent == []

    await index_worker.handle(ready)

    assert (await read_job(session, ready.sync_job_id)).status == SyncJobStatus.SUCCEEDED
    assert producer.sent == [knowledge_updated(ready)]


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
    # The newer job stored these. Reading them in this job's commit would fail.
    await save_files(session, repository, ["README.md"])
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
    chunk_index: ChunkIndex,
) -> None:
    # The job was finished, but the worker stopped before Kafka took knowledge.updated.
    ready = await save_analysed_job(session, repository, SyncJobStatus.SUCCEEDED)
    chunks = chunk_files({"README.md": b"# Shop"}, "octocat/Hello-World")
    await chunk_index.replace_chunks(repository.github_id, FIRST_SHA, chunks)

    await index_worker.handle(ready)

    await session.refresh(repository)
    assert repository.last_synced_sha is None
    assert producer.sent == [knowledge_updated(ready, chunk_count=1)]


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
