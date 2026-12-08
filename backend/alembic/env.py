import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import URL, Connection, pool
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from app.db.models import Base
from app.db.session import build_database_url

config = context.config

if config.config_file_name is not None:
    # Keep loggers that already exist, such as the app's when the tests run migrations.
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def read_database_url() -> URL:
    # The tests pass the URL of their own database; the command line uses the settings in .env.
    url: URL | None = config.attributes.get("database_url")
    return url if url is not None else build_database_url(Settings())


def run_migrations_offline() -> None:
    # "alembic upgrade head --sql" prints the SQL instead of running it.
    context.configure(url=read_database_url(), target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    # Alembic's migration code is synchronous, so it runs inside run_sync on an async connection.
    engine = create_async_engine(read_database_url(), poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(run_migrations)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
