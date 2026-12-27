import asyncio
from collections.abc import Callable
from typing import Any

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import URL, Connection, inspect, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.db.models import Base

TABLES = {
    "organizations",
    "departments",
    "teams",
    "users",
    "projects",
    "project_members",
    "repositories",
    "project_repositories",
    "user_commit_identities",
    "sync_jobs",
    "issues",
    "releases",
    "milestones",
    "repo_files",
    "technologies",
    "repo_technologies",
    "datasets",
    "repo_datasets",
    "contributors",
    "contributor_files",
    "readme_checklist_items",
    "chat_sessions",
    "chat_messages",
    "answer_citations",
    "answer_feedback",
    "audit_log",
}
# Written against the schema of revision 0001, in which a supervisor has no department.
INSERT_SUPERVISOR_WITH_TEAM = """
WITH organization AS (
    INSERT INTO organizations (name) VALUES ('Example') RETURNING id
), department AS (
    INSERT INTO departments (organization_id, name)
    SELECT id, 'Engineering' FROM organization RETURNING id
), supervisor AS (
    INSERT INTO users (email, full_name, role)
    VALUES ('supervisor@example.test', 'Supervisor', 'supervisor') RETURNING id
)
INSERT INTO teams (department_id, name, supervisor_id)
SELECT department.id, 'Platform', supervisor.id FROM department, supervisor
"""
SELECT_SUPERVISOR_AND_TEAM_DEPARTMENTS = """
SELECT users.department_id, teams.department_id FROM users
JOIN teams ON teams.supervisor_id = users.id
WHERE users.email = 'supervisor@example.test'
"""


def run_in_database[T](database_url: URL, work: Callable[[Connection], T]) -> T:
    # Inspection and comparison are synchronous, so they run inside run_sync. begin() commits
    # at the end, so the same helper also writes.
    async def run() -> T:
        engine = create_async_engine(database_url)
        async with engine.begin() as connection:
            result = await connection.run_sync(work)
        await engine.dispose()
        return result

    return asyncio.run(run())


def read_table_names(connection: Connection) -> set[str]:
    return set(inspect(connection).get_table_names()) - {"alembic_version"}


def compare_with_models(connection: Connection) -> list[Any]:
    return compare_metadata(MigrationContext.configure(connection), Base.metadata)


def insert_supervisor_with_team(connection: Connection) -> None:
    connection.execute(text(INSERT_SUPERVISOR_WITH_TEAM))


def read_supervisor_and_team_departments(connection: Connection) -> tuple[Any, ...]:
    return tuple(connection.execute(text(SELECT_SUPERVISOR_AND_TEAM_DEPARTMENTS)).one())


def delete_hierarchy_rows(connection: Connection) -> None:
    # Other tests roll back their changes, so these are the only rows the test database holds.
    for table in ("teams", "users", "departments", "organizations"):
        connection.execute(text(f"DELETE FROM {table}"))


def test_downgrade_removes_the_tables_and_upgrade_restores_them(
    alembic_config: Config, migrated_database_url: URL
) -> None:
    command.downgrade(alembic_config, "base")
    assert run_in_database(migrated_database_url, read_table_names) == set()

    command.upgrade(alembic_config, "head")
    assert run_in_database(migrated_database_url, read_table_names) == TABLES


def test_migrations_create_the_schema_the_models_describe(migrated_database_url: URL) -> None:
    assert run_in_database(migrated_database_url, compare_with_models) == []


def test_upgrade_gives_each_supervisor_the_department_of_their_teams(
    alembic_config: Config, migrated_database_url: URL
) -> None:
    command.downgrade(alembic_config, "0001")
    try:
        run_in_database(migrated_database_url, insert_supervisor_with_team)
        command.upgrade(alembic_config, "0002")

        supervisor_department, team_department = run_in_database(
            migrated_database_url, read_supervisor_and_team_departments
        )
        assert supervisor_department == team_department
    finally:
        command.upgrade(alembic_config, "head")
        run_in_database(migrated_database_url, delete_hierarchy_rows)
