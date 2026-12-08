import asyncio
from collections.abc import Callable
from typing import Any

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import URL, Connection, inspect
from sqlalchemy.ext.asyncio import create_async_engine

from app.db.models import Base

HIERARCHY_TABLES = {"organizations", "departments", "teams", "users"}


def read_from_database[T](database_url: URL, read: Callable[[Connection], T]) -> T:
    # Inspection and comparison are synchronous, so they run inside run_sync.
    async def run() -> T:
        engine = create_async_engine(database_url)
        async with engine.connect() as connection:
            result = await connection.run_sync(read)
        await engine.dispose()
        return result

    return asyncio.run(run())


def read_table_names(connection: Connection) -> set[str]:
    return set(inspect(connection).get_table_names()) - {"alembic_version"}


def compare_with_models(connection: Connection) -> list[Any]:
    return compare_metadata(MigrationContext.configure(connection), Base.metadata)


def test_downgrade_removes_the_tables_and_upgrade_restores_them(
    alembic_config: Config, migrated_database_url: URL
) -> None:
    command.downgrade(alembic_config, "base")
    assert read_from_database(migrated_database_url, read_table_names) == set()

    command.upgrade(alembic_config, "head")
    assert read_from_database(migrated_database_url, read_table_names) == HIERARCHY_TABLES


def test_migrations_create_the_schema_the_models_describe(migrated_database_url: URL) -> None:
    assert read_from_database(migrated_database_url, compare_with_models) == []
