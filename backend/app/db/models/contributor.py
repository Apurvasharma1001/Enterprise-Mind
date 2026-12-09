from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Identity, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base


class RepositoryContributor(Base):
    """The commits of one author address in one repository (FR-15)."""

    __tablename__ = "contributors"
    __table_args__ = (
        UniqueConstraint("repository_id", "git_email"),
        CheckConstraint("git_email = lower(git_email)", name="git_email_lowercase"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"))
    git_name: Mapped[str] = mapped_column(Text)
    # Git does not check what an author writes as their address, so unlike users.email this
    # column has no length limit.
    git_email: Mapped[str] = mapped_column(Text)
    github_login: Mapped[str | None] = mapped_column(Text)
    # The user the address or GitHub login belongs to; None for people outside the organization.
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    commit_count: Mapped[int]
    first_commit_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_commit_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ContributorFile(Base):
    """A file a contributor changed: in how many of their commits, and when they last did."""

    __tablename__ = "contributor_files"
    __table_args__ = (UniqueConstraint("contributor_id", "path"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    # The rows of a contributor are rebuilt with it at each sync, so deleting it deletes them.
    contributor_id: Mapped[int] = mapped_column(ForeignKey("contributors.id", ondelete="CASCADE"))
    path: Mapped[str] = mapped_column(Text)
    times: Mapped[int]
    last_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
