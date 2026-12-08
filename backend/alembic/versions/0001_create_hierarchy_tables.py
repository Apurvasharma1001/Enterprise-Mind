"""Create the organization hierarchy tables.

Revision ID: 0001
Revises:
Create Date: 2026-12-08
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# Copied from app/db/models/user.py on purpose: a migration records the schema at one point in time,
# so it must not change when the models change later.
POSITION_MATCHES_ROLE = (
    "(role = 'member' AND team_id IS NOT NULL AND department_id IS NULL)"
    " OR (role = 'department_head' AND department_id IS NOT NULL AND team_id IS NULL)"
    " OR (role IN ('org_manager', 'supervisor') AND team_id IS NULL AND department_id IS NULL)"
)


def upgrade() -> None:
    op.create_table(
        "organizations",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organizations")),
    )
    op.create_table(
        "departments",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_departments")),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_departments_organization_id_organizations"),
        ),
        sa.UniqueConstraint(
            "organization_id", "name", name=op.f("uq_departments_organization_id_name")
        ),
    )
    # The users table does not exist yet, so the supervisor key is added at the end.
    op.create_table(
        "teams",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("department_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("supervisor_id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_teams")),
        sa.ForeignKeyConstraint(
            ["department_id"], ["departments.id"], name=op.f("fk_teams_department_id_departments")
        ),
        sa.UniqueConstraint("department_id", "name", name=op.f("uq_teams_department_id_name")),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), sa.Identity(), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=True),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("role", sa.String(length=15), nullable=False),
        sa.Column("team_id", sa.Integer(), nullable=True),
        sa.Column("department_id", sa.Integer(), nullable=True),
        sa.Column("github_username", sa.String(length=39), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.ForeignKeyConstraint(["team_id"], ["teams.id"], name=op.f("fk_users_team_id_teams")),
        sa.ForeignKeyConstraint(
            ["department_id"], ["departments.id"], name=op.f("fk_users_department_id_departments")
        ),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
        sa.UniqueConstraint("department_id", name=op.f("uq_users_department_id")),
        sa.UniqueConstraint("github_username", name=op.f("uq_users_github_username")),
        sa.CheckConstraint(
            "role IN ('org_manager', 'department_head', 'supervisor', 'member')",
            name=op.f("ck_users_role"),
        ),
        sa.CheckConstraint(POSITION_MATCHES_ROLE, name=op.f("ck_users_position_matches_role")),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_users_email_lowercase")),
        sa.CheckConstraint(
            "github_username = lower(github_username)",
            name=op.f("ck_users_github_username_lowercase"),
        ),
    )
    op.create_foreign_key(
        op.f("fk_teams_supervisor_id_users"), "teams", "users", ["supervisor_id"], ["id"]
    )


def downgrade() -> None:
    op.drop_constraint(op.f("fk_teams_supervisor_id_users"), "teams", type_="foreignkey")
    op.drop_table("users")
    op.drop_table("teams")
    op.drop_table("departments")
    op.drop_table("organizations")
