from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Identity, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base


class Issue(Base):
    """An issue or a pull request; GitHub numbers both in one sequence per repository."""

    __tablename__ = "issues"
    __table_args__ = (UniqueConstraint("repository_id", "number"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"))
    number: Mapped[int]
    is_pull_request: Mapped[bool]
    title: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # GitHub names an issue's milestone by its title, which is the milestone's key within the
    # repository in the milestones table too.
    milestone: Mapped[str | None] = mapped_column(Text)


class Release(Base):
    __tablename__ = "releases"
    __table_args__ = (UniqueConstraint("repository_id", "tag"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"))
    tag: Mapped[str] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Milestone(Base):
    """A milestone with its issue counts, one of the completion signals of FR-33."""

    __tablename__ = "milestones"
    __table_args__ = (UniqueConstraint("repository_id", "title"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"))
    title: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    open_issues: Mapped[int]
    closed_issues: Mapped[int]
    due_on: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
