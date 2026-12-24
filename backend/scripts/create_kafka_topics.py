"""Create the Kafka topics of the ingestion pipeline, each with a dead-letter topic (D-40).

Run from the backend folder once Kafka is up: uv run python -m scripts.create_kafka_topics
"""

import asyncio

from aiokafka.admin import AIOKafkaAdminClient, NewTopic
from aiokafka.errors import KafkaError, TopicAlreadyExistsError, for_code

from app.config import Settings
from app.events.topics import Topic, dead_letter_topic

# One worker of each kind reads a topic, one event at a time. More partitions would only serve
# more copies of a worker, which the memory budget (SRS Appendix B) does not plan for.
PARTITIONS = 1
# The single broker holds the only copy of each message.
REPLICATION_FACTOR = 1
NO_ERROR = 0


class TopicCreationFailed(Exception):
    """Kafka refused to create a topic; the message names each topic and Kafka's error."""


def list_pipeline_topics() -> list[str]:
    return [name for topic in Topic for name in (topic.value, dead_letter_topic(topic))]


async def create_missing_topics(bootstrap_servers: str, names: list[str]) -> list[str]:
    """Create the topics that do not exist yet and return their names."""
    admin = AIOKafkaAdminClient(bootstrap_servers=bootstrap_servers)
    await admin.start()
    try:
        # This asks for the topics that exist too. A list of them, read first, could miss one:
        # Kafka lists a new topic only a moment after creating it.
        response = await admin.create_topics(
            [NewTopic(name, PARTITIONS, REPLICATION_FACTOR) for name in names]
        )
    finally:
        await admin.close()
    # Kafka answers with an error code per topic instead of failing the whole request. aiokafka
    # builds an answer's fields from Kafka's protocol at run time, so mypy cannot see topic_errors.
    topic_errors = response.topic_errors  # type: ignore[attr-defined]
    code_of_topic = {topic: code for topic, code, *_ in topic_errors}
    failures = [
        f"{topic}: {for_code(code).__name__}"
        for topic, code in code_of_topic.items()
        if code not in (NO_ERROR, TopicAlreadyExistsError.errno)
    ]
    if failures:
        raise TopicCreationFailed("; ".join(failures))
    return [name for name in names if code_of_topic[name] == NO_ERROR]


def main() -> None:
    names = list_pipeline_topics()
    try:
        created = asyncio.run(create_missing_topics(Settings().kafka_bootstrap_servers, names))
    except (TopicCreationFailed, KafkaError) as error:
        raise SystemExit(f"Topics not created: {error}") from None
    if created:
        print(f"Created {len(created)} topics: {', '.join(created)}")
    else:
        print(f"All {len(names)} topics exist already.")


if __name__ == "__main__":
    main()
