"""A stand-in for the Kafka producer that keeps the events it is given instead of sending them."""

from aiokafka.errors import KafkaConnectionError
from pydantic import BaseModel

from app.events.producer import EventProducer


class RecordingProducer(EventProducer):
    """Keeps each event with its topic; when unreachable, it fails as if Kafka were down."""

    def __init__(self) -> None:
        # EventProducer's Kafka client is never made, so nothing connects to a broker.
        self.sent: list[tuple[str, BaseModel]] = []
        self.unreachable = False

    async def send_message(self, topic: str, key: bytes | None, message: BaseModel) -> None:
        if self.unreachable:
            raise KafkaConnectionError("Kafka is not reachable")
        self.sent.append((topic, message))
