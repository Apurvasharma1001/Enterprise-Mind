import logging
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from neo4j import AsyncDriver
from neo4j.exceptions import DriverError, Neo4jError
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.workflow import Connections
from app.config import Settings, get_settings
from app.events.producer import EventProducer
from app.events.sync_status import SyncStatusChannel
from app.github.client import GitHubClient, create_github_client
from app.knowledge.graph_writer import copy_to_graph

logger = logging.getLogger(__name__)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    # One session per request, closed once the response has been sent.
    session_factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    async with session_factory() as session:
        yield session


def get_redis(request: Request) -> Redis:
    redis: Redis = request.app.state.redis
    return redis


def get_knowledge_graph(request: Request) -> AsyncDriver:
    graph: AsyncDriver = request.app.state.graph
    return graph


def get_event_producer(request: Request) -> EventProducer:
    producer: EventProducer = request.app.state.producer
    return producer


def get_answer_connections(request: Request) -> Connections:
    connections: Connections = request.app.state.answer_connections
    return connections


AppSettings = Annotated[Settings, Depends(get_settings)]
DatabaseSession = Annotated[AsyncSession, Depends(get_session)]
RedisClient = Annotated[Redis, Depends(get_redis)]
KafkaProducer = Annotated[EventProducer, Depends(get_event_producer)]
KnowledgeGraph = Annotated[AsyncDriver, Depends(get_knowledge_graph)]
AnswerConnections = Annotated[Connections, Depends(get_answer_connections)]


async def get_edit_session(
    session: DatabaseSession, graph: KnowledgeGraph
) -> AsyncIterator[AsyncSession]:
    """The request's session, for a route whose edit has to reach the knowledge graph too."""
    yield session
    # FastAPI goes on here after the response has been sent, unless the route raised an error, so
    # the user does not wait for the graph.
    try:
        await copy_to_graph(graph, session)
    except (DriverError, Neo4jError) as error:
        # The edit is stored in PostgreSQL. The next edit or sync brings the graph up to date.
        logger.warning("an edit did not reach the knowledge graph: %s", error)


EditSession = Annotated[AsyncSession, Depends(get_edit_session)]


def get_status_channel(redis: RedisClient) -> SyncStatusChannel:
    return SyncStatusChannel(redis)


StatusChannel = Annotated[SyncStatusChannel, Depends(get_status_channel)]


async def get_github_client(settings: AppSettings) -> AsyncIterator[GitHubClient]:
    # Built per request and closed with it; without GITHUB_TOKEN only routes that ask GitHub fail.
    async with create_github_client(settings) as github:
        yield github


GitHubApi = Annotated[GitHubClient, Depends(get_github_client)]
