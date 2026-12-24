"""Keep the checklist items of each repository's README.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "readme_checklist_items",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("repository_id", sa.Integer(), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("line", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("is_done", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_readme_checklist_items")),
        sa.ForeignKeyConstraint(
            ["repository_id"],
            ["repositories.id"],
            name=op.f("fk_readme_checklist_items_repository_id_repositories"),
        ),
        sa.UniqueConstraint(
            "repository_id",
            "path",
            "line",
            name=op.f("uq_readme_checklist_items_repository_id_path_line"),
        ),
    )


def downgrade() -> None:
    op.drop_table("readme_checklist_items")
