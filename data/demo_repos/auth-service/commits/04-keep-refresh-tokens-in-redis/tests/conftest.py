from collections.abc import Iterator

import fakeredis
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import Settings, get_settings
from app.database import get_session
from app.main import app
from app.models import Base
from app.redis_client import get_redis

TEST_SETTINGS = Settings(_env_file=None, jwt_secret="a-test-secret-that-is-at-least-32-bytes")


@pytest.fixture
def engine() -> Engine:
    # StaticPool keeps one connection, and with it the in-memory database, for the whole test.
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    return engine


@pytest.fixture
def redis() -> fakeredis.FakeRedis:
    # A server of its own, so no test sees the keys of another.
    return fakeredis.FakeRedis(server=fakeredis.FakeServer(), decode_responses=True)


@pytest.fixture
def client(engine: Engine, redis: fakeredis.FakeRedis) -> Iterator[TestClient]:
    def get_test_session() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = get_test_session
    app.dependency_overrides[get_redis] = lambda: redis
    app.dependency_overrides[get_settings] = lambda: TEST_SETTINGS
    yield TestClient(app)
    app.dependency_overrides.clear()
