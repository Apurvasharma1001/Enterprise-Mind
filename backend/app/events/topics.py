"""Kafka topics of the ingestion pipeline and the events they carry (SRS 3.3, D-40)."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel

DEAD_LETTER_SUFFIX = ".dlq"


class Topic(StrEnum):
    SYNC_REQUESTED = "repo.sync.requested"
    SNAPSHOT_READY = "repo.snapshot.ready"
    ANALYSIS_READY = "repo.analysis.ready"
    KNOWLEDGE_UPDATED = "knowledge.updated"


class SyncReason(StrEnum):
    LINKED = "linked"
    RESYNC = "resync"


class RepositoryEvent(BaseModel):
    """An event about one repository; its Kafka message is keyed by the repository id."""

    repository_id: int


class SyncRequested(RepositoryEvent):
    reason: SyncReason
    # The user who linked the repository or asked for the resync; None when a script asked.
    requested_by: int | None


class SnapshotReady(RepositoryEvent):
    sync_job_id: int
    head_sha: str
    # A first sync rebuilds everything and lists no paths, which keeps the message of a large
    # repository under Kafka's 1 MB limit.
    full_rebuild: bool
    changed_paths: list[str]
    deleted_paths: list[str]


class AnalysisReady(RepositoryEvent):
    sync_job_id: int
    head_sha: str


class KnowledgeUpdated(RepositoryEvent):
    sync_job_id: int
    head_sha: str


class DeadLetter(BaseModel):
    """A message that a worker could not handle, kept with its error for the developer."""

    topic: str
    partition: int
    offset: int
    # The message as it arrived, which may not be valid JSON.
    value: str
    error: str
    failed_at: datetime


def dead_letter_topic(topic: str) -> str:
    return f"{topic}{DEAD_LETTER_SUFFIX}"
