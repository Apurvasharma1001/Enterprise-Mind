"""Create the table of the email addresses users write commits with.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-08
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_commit_identities",
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("email", name=op.f("pk_user_commit_identities")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_user_commit_identities_user_id_users")
        ),
        sa.CheckConstraint(
            "email = lower(email)", name=op.f("ck_user_commit_identities_email_lowercase")
        ),
    )
    op.create_index(
        op.f("ix_user_commit_identities_user_id"), "user_commit_identities", ["user_id"]
    )


def downgrade() -> None:
    op.drop_table("user_commit_identities")
