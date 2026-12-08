"""Give supervisors a department and allow one active head per department.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-08
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# Copied from app/db/models/user.py on purpose, as in 0001: a migration records the schema at one
# point in time, so it must not change when the models change later.
OLD_POSITION_MATCHES_ROLE = (
    "(role = 'member' AND team_id IS NOT NULL AND department_id IS NULL)"
    " OR (role = 'department_head' AND department_id IS NOT NULL AND team_id IS NULL)"
    " OR (role IN ('org_manager', 'supervisor') AND team_id IS NULL AND department_id IS NULL)"
)
NEW_POSITION_MATCHES_ROLE = (
    "(role = 'member' AND team_id IS NOT NULL AND department_id IS NULL)"
    " OR (role IN ('department_head', 'supervisor') AND department_id IS NOT NULL"
    " AND team_id IS NULL)"
    " OR (role = 'org_manager' AND team_id IS NULL AND department_id IS NULL)"
)
ACTIVE_DEPARTMENT_HEAD = "role = 'department_head' AND is_active"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_users_position_matches_role"), "users", type_="check")
    op.drop_constraint(op.f("uq_users_department_id"), "users", type_="unique")
    # Existing supervisors join the department of their teams. The seed file keeps all of one
    # supervisor's teams in one department; a supervisor without a team stops the migration at
    # the CHECK below.
    op.execute(
        "UPDATE users SET department_id = teams.department_id FROM teams"
        " WHERE teams.supervisor_id = users.id AND users.role = 'supervisor'"
    )
    op.create_check_constraint(
        op.f("ck_users_position_matches_role"), "users", NEW_POSITION_MATCHES_ROLE
    )
    op.create_index(
        op.f("uq_users_active_department_head"),
        "users",
        ["department_id"],
        unique=True,
        postgresql_where=sa.text(ACTIVE_DEPARTMENT_HEAD),
    )
    op.create_unique_constraint(op.f("uq_users_id_department_id"), "users", ["id", "department_id"])
    op.drop_constraint(op.f("fk_teams_supervisor_id_users"), "teams", type_="foreignkey")
    op.create_foreign_key(
        op.f("fk_teams_supervisor_id_users"),
        "teams",
        "users",
        ["supervisor_id", "department_id"],
        ["id", "department_id"],
    )


def downgrade() -> None:
    op.drop_constraint(op.f("fk_teams_supervisor_id_users"), "teams", type_="foreignkey")
    op.create_foreign_key(
        op.f("fk_teams_supervisor_id_users"), "teams", "users", ["supervisor_id"], ["id"]
    )
    op.drop_constraint(op.f("uq_users_id_department_id"), "users", type_="unique")
    op.drop_index(op.f("uq_users_active_department_head"), table_name="users")
    op.drop_constraint(op.f("ck_users_position_matches_role"), "users", type_="check")
    op.execute("UPDATE users SET department_id = NULL WHERE role = 'supervisor'")
    op.create_check_constraint(
        op.f("ck_users_position_matches_role"), "users", OLD_POSITION_MATCHES_ROLE
    )
    op.create_unique_constraint(op.f("uq_users_department_id"), "users", ["department_id"])
