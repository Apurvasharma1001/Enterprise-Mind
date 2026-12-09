from sqlalchemy import ForeignKey, Identity, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.analysis.dataset_rules import DatasetKind, DetectionRule
from app.db.models.base import Base, build_text_enum


class Dataset(Base):
    """A dataset some repository uses, stored once for all the repositories that use it."""

    __tablename__ = "datasets"
    __table_args__ = (UniqueConstraint("kind", "name"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    kind: Mapped[DatasetKind] = mapped_column(build_text_enum(DatasetKind, "kind"))


class RepositoryDataset(Base):
    """A dataset a repository uses, with the file and line that show it (FR-13)."""

    __tablename__ = "repo_datasets"
    __table_args__ = (UniqueConstraint("repository_id", "dataset_id", "evidence_path"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"))
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id"))
    evidence_path: Mapped[str] = mapped_column(Text)
    evidence_line: Mapped[int | None]
    detection_rule: Mapped[DetectionRule] = mapped_column(
        build_text_enum(DetectionRule, "detection_rule")
    )
