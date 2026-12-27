"""Keep each question as the Memory Agent has written it in full.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-26
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chat_messages", sa.Column("complete_question", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("chat_messages", "complete_question")
