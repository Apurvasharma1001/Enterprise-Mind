"""The loop every worker runs: read one topic and handle its events one at a time (D-40)."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from aiokafka import AIOKafkaConsumer, ConsumerRecord, TopicPartition
from pydantic import ValidationError

from app.events.producer import EventProducer
from app.events.topics import DeadLetter, RepositoryEvent, dead_letter_topic
from app.github.rate_limit import RateLimitExhausted

logger = logging.getLogger(__name__)

# After a failed attempt the worker waits 5 seconds, then 30, so a short network or GitHub
# outage passes; the third failure sends the event to the dead-letter topic (NFR-10).
RETRY_DELAYS_SECONDS = (5.0, 30.0)
# Kafka hands the events of a worker that has not asked for more in this time to another worker.
# Handling one event can take long: a clone may run for 10 minutes, and a worker waits up to an
# hour for GitHub's rate limit to reset (FR-21).
MAX_POLL_INTERVAL_MS = 2 * 60 * 60 * 1000


@dataclass(frozen=True)
class Worker[Event: RepositoryEvent]:
    """A worker's name, which is also its Kafka consumer group, its topic and its handlers."""

    name: str
    topic: str
    event_type: type[Event]
    handle: Callable[[Event], Awaitable[None]]
    # Given an event that keeps failing and its last error, before the event goes to the
    # dead-letter topic, so its sync job is closed instead of waiting forever (D-42).
    handle_failure: Callable[[Event, str], Awaitable[None]]


async def run_worker[Event: RepositoryEvent](
    worker: Worker[Event],
    bootstrap_servers: str,
    retry_delays: Sequence[float] = RETRY_DELAYS_SECONDS,
) -> None:
    """Handle the worker's events until the task running it is cancelled."""
    consumer = AIOKafkaConsumer(
        worker.topic,
        bootstrap_servers=bootstrap_servers,
        group_id=worker.name,
        # The worker commits an event's offset only after handling it, so an event that was being
        # handled when the worker stopped is handled again when it starts.
        enable_auto_commit=False,
        # A worker that starts for the first time reads every event Kafka still keeps.
        auto_offset_reset="earliest",
        max_poll_interval_ms=MAX_POLL_INTERVAL_MS,
    )
    async with EventProducer(bootstrap_servers) as producer:
        await consumer.start()
        try:
            async for message in consumer:
                await handle_message(worker, message, producer, retry_delays)
                partition = TopicPartition(message.topic, message.partition)
                await consumer.commit({partition: message.offset + 1})
        finally:
            await consumer.stop()


async def handle_message[Event: RepositoryEvent](
    worker: Worker[Event],
    message: ConsumerRecord[bytes, bytes],
    producer: EventProducer,
    retry_delays: Sequence[float],
) -> None:
    try:
        event = worker.event_type.model_validate_json(message.value or b"")
    except ValidationError as error:
        # Retrying cannot help a message that does not match the event's schema.
        await send_dead_letter(producer, message, f"unreadable event: {error}")
        return
    last_error = await handle_with_retries(worker.handle, event, retry_delays)
    if last_error is not None:
        # Handled first, so the job of every event in a dead-letter topic is already closed.
        await worker.handle_failure(event, last_error)
        await send_dead_letter(producer, message, last_error)


async def handle_with_retries[Event: RepositoryEvent](
    handle: Callable[[Event], Awaitable[None]], event: Event, retry_delays: Sequence[float]
) -> str | None:
    """Handle an event, retrying after failures; return the last error if every attempt failed."""
    failed_attempts = 0
    while True:
        try:
            await handle(event)
            return None
        except RateLimitExhausted as error:
            # Waiting for GitHub's reset is not a failed attempt (FR-21).
            logger.warning("GitHub rate limit reached; pausing until %s", error.retry_at)
            await asyncio.sleep(max(0.0, (error.retry_at - datetime.now(UTC)).total_seconds()))
        except Exception as error:
            # One failing event must not stop the worker. The error is logged, and after the last
            # attempt it goes with the event to the dead-letter topic.
            failed_attempts += 1
            logger.exception(
                "repository %s: attempt %s failed", event.repository_id, failed_attempts
            )
            if failed_attempts > len(retry_delays):
                return f"{type(error).__name__}: {error}"
            await asyncio.sleep(retry_delays[failed_attempts - 1])


async def send_dead_letter(
    producer: EventProducer, message: ConsumerRecord[bytes, bytes], error: str
) -> None:
    dead_letter = DeadLetter(
        topic=message.topic,
        partition=message.partition,
        offset=message.offset,
        value=(message.value or b"").decode(errors="replace"),
        error=error,
        failed_at=datetime.now(UTC),
    )
    logger.error(
        "%s offset %s goes to the dead-letter topic: %s", message.topic, message.offset, error
    )
    await producer.send_message(dead_letter_topic(message.topic), message.key, dead_letter)
