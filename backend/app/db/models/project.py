from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Identity, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import NAME_MAX_LENGTH, Base, build_text_enum

DESCRIPTION_MAX_LENGTH = 2000


class ProjectStatus(StrEnum):
    PLANNED = "planned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ON_HOLD = "on_hold"


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (
        UniqueConstraint("team_id", "name"),
        CheckConstraint("declared_progress BETWEEN 0 AND 100", name="declared_progress_percentage"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH))
    description: Mapped[str | None] = mapped_column(String(DESCRIPTION_MAX_LENGTH))
    # What the project's people say about it (FR-09). Answers show both as declared, never as
    # measured (NFR-14).
    declared_status: Mapped[ProjectStatus] = mapped_column(
        build_text_enum(ProjectStatus, "declared_status"),
        server_default=ProjectStatus.PLANNED.value,
    )
    declared_progress: Mapped[int | None]
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))


class ProjectMember(Base):
    """A member of the project's team who works on the project (FR-07)."""

    __tablename__ = "project_members"

    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
