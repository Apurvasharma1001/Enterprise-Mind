from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from qdrant_client import AsyncQdrantClient
from redis.asyncio import Redis

from app.agents.workflow import Connections
from app.api import (
    ask,
    auth,
    health,
    hierarchy,
    project_facts,
    projects,
    repositories,
    sync_events,
    users,
)
from app.api.error_replies import add_error_replies
from app.config import get_settings
from app.db.session import create_database_engine, create_session_factory
from app.events.producer import EventProducer
from app.knowledge.graph_writer import create_graph_driver
from app.llm.ollama_client import OllamaClient
from app.retrieval.model_service_client import ModelServiceClient
from app.retrieval.vector_search import ChunkSearch


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # The database engine and the clients of the other services live as long as the app, and
    # requests share them.
    settings = get_settings()
    engine = create_database_engine(settings)
    app.state.session_factory = create_session_factory(engine)
    app.state.redis = Redis.from_url(settings.redis_url)
    app.state.graph = create_graph_driver(settings)
    qdrant = AsyncQdrantClient(url=settings.qdrant_url)
    async with (
        ModelServiceClient(settings.model_service_url) as model_service,
        OllamaClient(settings.ollama_base_url, settings.ollama_model) as ollama,
        # Linking a repository sends a sync request (D-42), so the app does not start without Kafka.
        EventProducer(settings.kafka_bootstrap_servers) as producer,
    ):
        app.state.answer_connections = Connections(
            app.state.session_factory,
            app.state.graph,
            ChunkSearch(qdrant, model_service),
            ollama,
        )
        app.state.producer = producer
        yield
    await qdrant.close()
    await app.state.graph.close()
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
        project_facts.router,
        repositories.router,
        sync_events.router,
        ask.router,
    )
    for router in routers:
        app.include_router(router, prefix="/api")
    add_error_replies(app)
    return app


app = create_app()
