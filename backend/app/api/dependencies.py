from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings, get_settings
from app.events.producer import EventProducer
from app.events.sync_status import SyncStatusChannel
from app.github.client import GitHubClient, create_github_client


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    # One session per request, closed once the response has been sent.
    session_factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    async with session_factory() as session:
        yield session


def get_redis(request: Request) -> Redis:
    redis: Redis = request.app.state.redis
    return redis


def get_event_producer(request: Request) -> EventProducer:
    producer: EventProducer = request.app.state.producer
    return producer


AppSettings = Annotated[Settings, Depends(get_settings)]
DatabaseSession = Annotated[AsyncSession, Depends(get_session)]
RedisClient = Annotated[Redis, Depends(get_redis)]
KafkaProducer = Annotated[EventProducer, Depends(get_event_producer)]


def get_status_channel(redis: RedisClient) -> SyncStatusChannel:
    return SyncStatusChannel(redis)


StatusChannel = Annotated[SyncStatusChannel, Depends(get_status_channel)]


async def get_github_client(settings: AppSettings) -> AsyncIterator[GitHubClient]:
    # Built per request and closed with it; without GITHUB_TOKEN only routes that ask GitHub fail.
    async with create_github_client(settings) as github:
        yield github


GitHubApi = Annotated[GitHubClient, Depends(get_github_client)]
