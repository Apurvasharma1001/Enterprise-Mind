"""Kafka topics of the ingestion pipeline and the events they carry (SRS 3.3, D-40, D-42)."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel

DEAD_LETTER_SUFFIX = ".dlq"


class Topic(StrEnum):
    SYNC_REQUESTED = "repo.sync.requested"
    SNAPSHOT_READY = "repo.snapshot.ready"
    ANALYSIS_READY = "repo.analysis.ready"
    KNOWLEDGE_UPDATED = "knowledge.updated"


class RepositoryEvent(BaseModel):
    """An event about one sync job; its Kafka message is keyed by the repository id."""

    repository_id: int
    sync_job_id: int


class SyncRequested(RepositoryEvent):
    """Asks the sync-worker to run a sync job, saved before the request was sent (D-42)."""


class SnapshotReady(RepositoryEvent):
    head_sha: str
    # True when no paths are listed and the whole clone is processed again: after a first sync,
    # for instance, or when the lists would pass Kafka's 1 MB message limit (D-42).
    full_rebuild: bool
    changed_paths: list[str]
    deleted_paths: list[str]


class AnalysisReady(RepositoryEvent):
    head_sha: str


class KnowledgeUpdated(RepositoryEvent):
    head_sha: str
    # How many chunks the search index holds for the repository (D-55).
    chunk_count: int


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
