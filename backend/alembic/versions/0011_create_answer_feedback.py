"""Create the table for the ratings of answers.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-27
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "answer_feedback",
        sa.Column("message_id", sa.Integer(), nullable=False),
        sa.Column("rating", sa.String(length=11), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("message_id", name=op.f("pk_answer_feedback")),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["chat_messages.id"],
            name=op.f("fk_answer_feedback_message_id_chat_messages"),
        ),
        sa.CheckConstraint(
            "rating IN ('helpful', 'not_helpful')", name=op.f("ck_answer_feedback_rating")
        ),
    )


def downgrade() -> None:
    op.drop_table("answer_feedback")
