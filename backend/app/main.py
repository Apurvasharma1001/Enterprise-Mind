from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from redis.asyncio import Redis

from app.api import auth, health, hierarchy, projects, repositories, users
from app.api.error_replies import add_error_replies
from app.config import get_settings
from app.db.session import create_database_engine, create_session_factory


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # The database engine and the Redis client live as long as the app, and each request
    # borrows a connection from their pools.
    settings = get_settings()
    engine = create_database_engine(settings)
    app.state.session_factory = create_session_factory(engine)
    app.state.redis = Redis.from_url(settings.redis_url)
    yield
    await app.state.redis.aclose()
    await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(title="EnterpriseMind", lifespan=lifespan)
    routers = (
        health.router,
        auth.router,
        users.router,
        hierarchy.router,
        projects.router,
        repositories.router,
    )
    for router in routers:
        app.include_router(router, prefix="/api")
    add_error_replies(app)
    return app


app = create_app()
