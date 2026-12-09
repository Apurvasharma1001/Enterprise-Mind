from sqlalchemy import ForeignKey, Identity, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.analysis.known_technologies import TechnologyCategory
from app.analysis.technologies import TechnologySource
from app.db.models.base import Base, build_text_enum


class Technology(Base):
    """A technology some repository uses, stored once for all the repositories that use it."""

    __tablename__ = "technologies"
    __table_args__ = (UniqueConstraint("name", "category"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    category: Mapped[TechnologyCategory] = mapped_column(
        build_text_enum(TechnologyCategory, "category")
    )


class RepositoryTechnology(Base):
    """A technology a repository uses, with the manifest that names it (FR-12)."""

    __tablename__ = "repo_technologies"
    __table_args__ = (
        # GitHub's languages name no evidence file. PostgreSQL treats each NULL as a different
        # value, so without NULLS NOT DISTINCT a language could be stored twice.
        UniqueConstraint(
            "repository_id", "technology_id", "evidence_path", postgresql_nulls_not_distinct=True
        ),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"))
    technology_id: Mapped[int] = mapped_column(ForeignKey("technologies.id"))
    version: Mapped[str | None] = mapped_column(Text)
    source: Mapped[TechnologySource] = mapped_column(build_text_enum(TechnologySource, "source"))
    evidence_path: Mapped[str | None] = mapped_column(Text)
