from sqlalchemy import ForeignKey, Identity, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base


class ReadmeChecklistItem(Base):
    """An item of the checklist in a repository's README, a completion signal of FR-33."""

    __tablename__ = "readme_checklist_items"
    __table_args__ = (UniqueConstraint("repository_id", "path", "line"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"))
    path: Mapped[str] = mapped_column(Text)
    line: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    is_done: Mapped[bool]
