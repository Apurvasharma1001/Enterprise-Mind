from sqlalchemy import ForeignKey, Identity, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base


class RepositoryFile(Base):
    """A file of the inventory of FR-14, as of the commit the last sync stored."""

    __tablename__ = "repo_files"
    __table_args__ = (UniqueConstraint("repository_id", "path"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"))
    path: Mapped[str] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(Text)
    size_bytes: Mapped[int]
    last_commit_sha: Mapped[str | None] = mapped_column(Text)
    last_author_email: Mapped[str | None] = mapped_column(Text)
