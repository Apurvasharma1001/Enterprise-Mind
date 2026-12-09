"""Send events to Kafka (SRS 3.3, D-40)."""

from typing import Self

from aiokafka import AIOKafkaProducer
from pydantic import BaseModel

from app.events.topics import RepositoryEvent


class EventProducer:
    """Sends events as JSON and waits until Kafka has stored each one."""

    def __init__(self, bootstrap_servers: str) -> None:
        self.kafka = AIOKafkaProducer(bootstrap_servers=bootstrap_servers)

    async def __aenter__(self) -> Self:
        await self.kafka.start()
        return self

    async def __aexit__(self, *exception_details: object) -> None:
        await self.kafka.stop()

    async def send(self, topic: str, event: RepositoryEvent) -> None:
        # Kafka keeps the messages of one key in order, so the events of a repository are handled
        # in the order they were sent, however many partitions a topic has.
        await self.send_message(topic, str(event.repository_id).encode(), event)

    async def send_message(self, topic: str, key: bytes | None, message: BaseModel) -> None:
        await self.kafka.send_and_wait(topic, value=message.model_dump_json().encode(), key=key)
