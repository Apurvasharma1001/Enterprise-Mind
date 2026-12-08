from sqlalchemy import URL
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import Settings


def build_database_url(settings: Settings) -> URL:
    # Built from parts rather than formatted as a string, so an "@" or "/" in the password is safe.
    return URL.create(
        "postgresql+asyncpg",
        username=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        host=settings.postgres_host,
        port=settings.postgres_port,
        database=settings.postgres_db,
    )


def create_database_engine(settings: Settings) -> AsyncEngine:
    return create_async_engine(build_database_url(settings))


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    # Expiring objects on commit would make the next attribute read query the database, which
    # async code cannot do implicitly.
    return async_sessionmaker(engine, expire_on_commit=False)
