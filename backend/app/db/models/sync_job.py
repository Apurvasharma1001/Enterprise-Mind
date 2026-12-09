from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, Identity, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base, build_text_enum


class SyncReason(StrEnum):
    LINKED = "linked"
    RESYNC = "resync"


class SyncJobStatus(StrEnum):
    """The stage a sync job has reached; each worker handles a job only at its own stage (D-41)."""

    SYNCING = "syncing"
    ANALYZING = "analyzing"
    INDEXING = "indexing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class SyncJob(Base):
    """One pass of a repository through the workers, from the sync request to the stored facts."""

    __tablename__ = "sync_jobs"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"), index=True)
    reason: Mapped[SyncReason] = mapped_column(build_text_enum(SyncReason, "reason"))
    status: Mapped[SyncJobStatus] = mapped_column(
        build_text_enum(SyncJobStatus, "status"), server_default=SyncJobStatus.SYNCING.value
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The commit whose facts the job stores, known once the sync-worker has fetched it.
    head_sha: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
