from datetime import datetime
from enum import StrEnum

from sqlalchemy import ARRAY, BigInteger, DateTime, ForeignKey, Identity, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base, build_text_enum


class SyncStatus(StrEnum):
    QUEUED = "queued"
    SYNCING = "syncing"
    INDEXED = "indexed"
    FAILED = "failed"


class Repository(Base):
    """A public GitHub repository, stored once however many projects link it."""

    __tablename__ = "repositories"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    # GitHub's own id stays the same when a repository is renamed or moves to another owner.
    # GitHub's ids will outgrow a 32-bit integer.
    github_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    owner: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    default_branch: Mapped[str] = mapped_column(Text)
    is_archived: Mapped[bool]
    pushed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stars: Mapped[int]
    license: Mapped[str | None] = mapped_column(Text)
    size_kb: Mapped[int]
    # GitHub's languages, the one with the most code first, which the sync-worker reads for the
    # analysis-worker; None until the first sync (D-42).
    languages: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    etag: Mapped[str | None] = mapped_column(Text)
    last_synced_sha: Mapped[str | None] = mapped_column(Text)
    # When the facts of last_synced_sha were stored; pushed_at tells when GitHub last changed.
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sync_status: Mapped[SyncStatus] = mapped_column(
        build_text_enum(SyncStatus, "sync_status"), server_default=SyncStatus.QUEUED.value
    )


class ProjectRepository(Base):
    __tablename__ = "project_repositories"

    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"), primary_key=True)
