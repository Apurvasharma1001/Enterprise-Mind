import asyncio
import contextlib
import uuid
from collections.abc import AsyncIterator

import pytest
from aiokafka import AIOKafkaConsumer, AIOKafkaProducer, TopicPartition
from aiokafka.admin import AIOKafkaAdminClient

from app.config import get_settings
from app.events.producer import EventProducer
from app.events.topics import DeadLetter, SyncRequested, dead_letter_topic
from app.workers.consumer import Worker, run_worker
from scripts.create_kafka_topics import TopicCreationFailed, create_missing_topics

pytestmark = pytest.mark.anyio

# Long enough for a worker to join its consumer group on a slow CI machine.
WAIT_SECONDS = 30
NO_DELAYS = (0.0, 0.0)


def bootstrap_servers() -> str:
    return get_settings().kafka_bootstrap_servers


def new_name(prefix: str) -> str:
    # Each test has its own topics and consumer groups, so no test sees another test's events.
    return f"{prefix}.{uuid.uuid4().hex}"


def sync_request(repository_id: int) -> SyncRequested:
    return SyncRequested(repository_id=repository_id, sync_job_id=1)


async def ignore_failure(event: SyncRequested, error: str) -> None:
    """The failure handler of workers whose events do not fail."""


async def delete_topics(names: list[str]) -> None:
    admin = AIOKafkaAdminClient(bootstrap_servers=bootstrap_servers())
    await admin.start()
    try:
        await admin.delete_topics(names)
    finally:
        await admin.close()


@pytest.fixture
async def topic() -> AsyncIterator[str]:
    """A new topic and its dead-letter topic, deleted after the test."""
    name = new_name("test")
    names = [name, dead_letter_topic(name)]
    await create_missing_topics(bootstrap_servers(), names)
    yield name
    await delete_topics(names)


@contextlib.asynccontextmanager
async def running(worker: Worker[SyncRequested]) -> AsyncIterator[None]:
    task = asyncio.create_task(run_worker(worker, bootstrap_servers(), NO_DELAYS))
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


async def send_events(topic: str, *repository_ids: int) -> None:
    async with EventProducer(bootstrap_servers()) as producer:
        for repository_id in repository_ids:
            await producer.send(topic, sync_request(repository_id))


async def read_committed_offset(group_id: str, topic: str) -> int | None:
    admin = AIOKafkaAdminClient(bootstrap_servers=bootstrap_servers())
    await admin.start()
    try:
        offsets = await admin.list_consumer_group_offsets(group_id)
    finally:
        await admin.close()
    committed = offsets.get(TopicPartition(topic, 0))
    return None if committed is None else committed.offset


async def wait_for_committed_offset(group_id: str, topic: str, offset: int) -> None:
    # The offsets live in Kafka, which cannot signal the test, so the test asks until they match.
    async with asyncio.timeout(WAIT_SECONDS):
        while True:
            if await read_committed_offset(group_id, topic) == offset:
                return
            await asyncio.sleep(0.2)


async def read_dead_letter(topic: str) -> DeadLetter:
    consumer = AIOKafkaConsumer(
        dead_letter_topic(topic),
        bootstrap_servers=bootstrap_servers(),
        auto_offset_reset="earliest",
    )
    await consumer.start()
    try:
        async with asyncio.timeout(WAIT_SECONDS):
            message = await consumer.getone()
    finally:
        await consumer.stop()
    return DeadLetter.model_validate_json(message.value or b"")


async def test_worker_handles_events_in_order_and_commits_each_one(topic: str) -> None:
    received: list[int] = []
    three_received = asyncio.Event()

    async def record(event: SyncRequested) -> None:
        received.append(event.repository_id)
        if len(received) == 3:
            three_received.set()

    group = new_name("test-worker")
    await send_events(topic, 3, 1, 2)
    async with running(Worker(group, topic, SyncRequested, record, ignore_failure)):
        async with asyncio.timeout(WAIT_SECONDS):
            await three_received.wait()
        # A restarted worker goes on after the committed offset, so nothing is handled twice.
        await wait_for_committed_offset(group, topic, 3)

    assert received == [3, 1, 2]


async def test_event_that_keeps_failing_is_reported_and_goes_to_the_dead_letter_topic(
    topic: str,
) -> None:
    attempts: list[int] = []
    failures: list[tuple[SyncRequested, str]] = []

    async def fail(event: SyncRequested) -> None:
        attempts.append(event.repository_id)
        raise RuntimeError("GitHub answered 502")

    async def record_failure(event: SyncRequested, error: str) -> None:
        failures.append((event, error))

    await send_events(topic, 7)
    async with running(Worker(new_name("test-worker"), topic, SyncRequested, fail, record_failure)):
        dead_letter = await read_dead_letter(topic)

    assert attempts == [7, 7, 7]
    assert failures == [(sync_request(7), "RuntimeError: GitHub answered 502")]
    assert (dead_letter.topic, dead_letter.offset) == (topic, 0)
    assert dead_letter.error == "RuntimeError: GitHub answered 502"
    assert SyncRequested.model_validate_json(dead_letter.value) == sync_request(7)


async def test_unreadable_message_goes_to_the_dead_letter_topic_without_retries(
    topic: str,
) -> None:
    handled: list[SyncRequested] = []

    async def record(event: SyncRequested) -> None:
        handled.append(event)

    producer = AIOKafkaProducer(bootstrap_servers=bootstrap_servers())
    await producer.start()
    try:
        await producer.send_and_wait(topic, b"not an event", key=b"7")
    finally:
        await producer.stop()
    worker = Worker(new_name("test-worker"), topic, SyncRequested, record, ignore_failure)
    async with running(worker):
        dead_letter = await read_dead_letter(topic)

    assert handled == []
    assert dead_letter.value == "not an event"
    assert dead_letter.error.startswith("unreadable event:")


async def test_topic_script_creates_only_the_missing_topics() -> None:
    first, second = new_name("test"), new_name("test")
    try:
        assert await create_missing_topics(bootstrap_servers(), [first]) == [first]
        assert await create_missing_topics(bootstrap_servers(), [first, second]) == [second]
        assert await create_missing_topics(bootstrap_servers(), [first, second]) == []
    finally:
        await delete_topics([first, second])


async def test_topic_script_names_the_topics_that_kafka_refuses() -> None:
    created = new_name("test")
    try:
        with pytest.raises(TopicCreationFailed, match=r"^no spaces: InvalidTopicError$"):
            await create_missing_topics(bootstrap_servers(), [created, "no spaces"])
    finally:
        await delete_topics([created])
