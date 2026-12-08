import asyncio
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import URL, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.config import Settings
from app.db.session import build_database_url

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def build_alembic_config(database_url: URL) -> Config:
    config = Config(ALEMBIC_INI)
    config.attributes["database_url"] = database_url
    return config


async def recreate_database(server_url: URL, database_name: str) -> None:
    # CREATE DATABASE cannot run inside a transaction, so this engine commits every statement.
    engine = create_async_engine(server_url, isolation_level="AUTOCOMMIT")
    async with engine.connect() as connection:
        # A database name cannot be a bound parameter, so it is quoted into the statement.
        await connection.execute(text(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)'))
        await connection.execute(text(f'CREATE DATABASE "{database_name}"'))
    await engine.dispose()


@pytest.fixture(scope="session")
def migrated_database_url() -> URL:
    """A database beside the main one, rebuilt on every run and migrated to the latest revision."""
    settings = Settings()
    main_url = build_database_url(settings)
    test_database = f"{settings.postgres_db}_test"
    asyncio.run(recreate_database(main_url, test_database))
    test_url = main_url.set(database=test_database)
    command.upgrade(build_alembic_config(test_url), "head")
    return test_url


@pytest.fixture
def alembic_config(migrated_database_url: URL) -> Config:
    return build_alembic_config(migrated_database_url)


@pytest.fixture
def anyio_backend() -> str:
    # asyncpg works only with asyncio.
    return "asyncio"


@pytest.fixture
async def session(migrated_database_url: URL) -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(migrated_database_url)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        # Commits inside a test only release a savepoint, so the rollback below undoes everything.
        async with AsyncSession(
            bind=connection, join_transaction_mode="create_savepoint"
        ) as session:
            yield session
        await transaction.rollback()
    await engine.dispose()
