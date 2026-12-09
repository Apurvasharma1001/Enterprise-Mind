"""Create the sync jobs and the tables of the facts the workers store about repositories.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-09
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.schema import SchemaItem

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

# In this order each table is dropped before the tables it refers to.
NEW_TABLES = (
    "contributor_files",
    "contributors",
    "repo_datasets",
    "datasets",
    "repo_technologies",
    "technologies",
    "repo_files",
    "milestones",
    "releases",
    "issues",
    "sync_jobs",
)


def upgrade() -> None:
    op.add_column(
        "repositories", sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True)
    )
    create_sync_jobs()
    create_github_activity_tables()
    op.create_table(
        "repo_files",
        *repository_columns("repo_files"),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("language", sa.Text(), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("last_commit_sha", sa.Text(), nullable=True),
        sa.Column("last_author_email", sa.Text(), nullable=True),
        sa.UniqueConstraint("repository_id", "path", name=op.f("uq_repo_files_repository_id_path")),
    )
    create_technology_tables()
    create_dataset_tables()
    create_contributor_tables()


def downgrade() -> None:
    for table in NEW_TABLES:
        op.drop_table(table)
    op.drop_column("repositories", "last_synced_at")


def repository_columns(table: str) -> list[SchemaItem]:
    """The id and the repository_id that the tables of a repository's facts start with."""
    return [
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("repository_id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
        sa.ForeignKeyConstraint(
            ["repository_id"],
            ["repositories.id"],
            name=op.f(f"fk_{table}_repository_id_repositories"),
        ),
    ]


def create_sync_jobs() -> None:
    op.create_table(
        "sync_jobs",
        *repository_columns("sync_jobs"),
        sa.Column("reason", sa.String(length=6), nullable=False),
        sa.Column("status", sa.String(length=9), server_default="syncing", nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("head_sha", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.CheckConstraint("reason IN ('linked', 'resync')", name=op.f("ck_sync_jobs_reason")),
        sa.CheckConstraint(
            "status IN ('syncing', 'analyzing', 'indexing', 'succeeded', 'failed')",
            name=op.f("ck_sync_jobs_status"),
        ),
    )
    op.create_index(op.f("ix_sync_jobs_repository_id"), "sync_jobs", ["repository_id"])


def create_github_activity_tables() -> None:
    op.create_table(
        "issues",
        *repository_columns("issues"),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("is_pull_request", sa.Boolean(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("milestone", sa.Text(), nullable=True),
        sa.UniqueConstraint("repository_id", "number", name=op.f("uq_issues_repository_id_number")),
    )
    op.create_table(
        "releases",
        *repository_columns("releases"),
        sa.Column("tag", sa.Text(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("repository_id", "tag", name=op.f("uq_releases_repository_id_tag")),
    )
    op.create_table(
        "milestones",
        *repository_columns("milestones"),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("open_issues", sa.Integer(), nullable=False),
        sa.Column("closed_issues", sa.Integer(), nullable=False),
        sa.Column("due_on", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "repository_id", "title", name=op.f("uq_milestones_repository_id_title")
        ),
    )


def create_technology_tables() -> None:
    op.create_table(
        "technologies",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=9), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_technologies")),
        sa.UniqueConstraint("name", "category", name=op.f("uq_technologies_name_category")),
        sa.CheckConstraint(
            "category IN ('language', 'framework', 'library', 'tool', 'database')",
            name=op.f("ck_technologies_category"),
        ),
    )
    op.create_table(
        "repo_technologies",
        *repository_columns("repo_technologies"),
        sa.Column("technology_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=13), nullable=False),
        sa.Column("evidence_path", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["technology_id"],
            ["technologies.id"],
            name=op.f("fk_repo_technologies_technology_id_technologies"),
        ),
        sa.UniqueConstraint(
            "repository_id",
            "technology_id",
            "evidence_path",
            name=op.f("uq_repo_technologies_repository_id_technology_id_evidence_path"),
            postgresql_nulls_not_distinct=True,
        ),
        sa.CheckConstraint(
            "source IN ('manifest', 'languages_api')", name=op.f("ck_repo_technologies_source")
        ),
    )


def create_dataset_tables() -> None:
    op.create_table(
        "datasets",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_datasets")),
        sa.UniqueConstraint("kind", "name", name=op.f("uq_datasets_kind_name")),
        sa.CheckConstraint(
            "kind IN ('local_file', 'hub', 'kaggle', 'url', 'library')",
            name=op.f("ck_datasets_kind"),
        ),
    )
    op.create_table(
        "repo_datasets",
        *repository_columns("repo_datasets"),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("evidence_path", sa.Text(), nullable=False),
        sa.Column("evidence_line", sa.Integer(), nullable=True),
        sa.Column("detection_rule", sa.String(length=19), nullable=False),
        sa.ForeignKeyConstraint(
            ["dataset_id"], ["datasets.id"], name=op.f("fk_repo_datasets_dataset_id_datasets")
        ),
        sa.UniqueConstraint(
            "repository_id",
            "dataset_id",
            "evidence_path",
            name=op.f("uq_repo_datasets_repository_id_dataset_id_evidence_path"),
        ),
        sa.CheckConstraint(
            "detection_rule IN ('data_file', 'git_lfs_pointer', 'dvc_file', 'pandas_reader',"
            " 'hugging_face_loader', 'torchvision_dataset', 'kaggle_download', 'dataset_link')",
            name=op.f("ck_repo_datasets_detection_rule"),
        ),
    )


def create_contributor_tables() -> None:
    op.create_table(
        "contributors",
        *repository_columns("contributors"),
        sa.Column("git_name", sa.Text(), nullable=False),
        sa.Column("git_email", sa.Text(), nullable=False),
        sa.Column("github_login", sa.Text(), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("commit_count", sa.Integer(), nullable=False),
        sa.Column("first_commit_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_commit_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_contributors_user_id_users")
        ),
        sa.UniqueConstraint(
            "repository_id", "git_email", name=op.f("uq_contributors_repository_id_git_email")
        ),
        sa.CheckConstraint(
            "git_email = lower(git_email)", name=op.f("ck_contributors_git_email_lowercase")
        ),
    )
    op.create_table(
        "contributor_files",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("contributor_id", sa.Integer(), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("times", sa.Integer(), nullable=False),
        sa.Column("last_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_contributor_files")),
        sa.ForeignKeyConstraint(
            ["contributor_id"],
            ["contributors.id"],
            name=op.f("fk_contributor_files_contributor_id_contributors"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "contributor_id", "path", name=op.f("uq_contributor_files_contributor_id_path")
        ),
    )
