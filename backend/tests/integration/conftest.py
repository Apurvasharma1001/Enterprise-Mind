import asyncio
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, MockTransport
from neo4j import AsyncDriver, AsyncGraphDatabase
from qdrant_client import AsyncQdrantClient, QdrantClient, models
from redis.asyncio import Redis
from sqlalchemy import URL, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.agents.workflow import Connections
from app.api.dependencies import (
    get_edit_session,
    get_event_producer,
    get_github_client,
    get_redis,
    get_session,
    get_status_channel,
)
from app.auth.tokens import create_access_token
from app.config import Settings, get_settings
from app.db.models import (
    Department,
    Project,
    ProjectMember,
    ProjectRepository,
    Repository,
    Team,
    User,
)
from app.db.session import build_database_url
from app.github.client import GitHubClient
from app.knowledge.graph_writer import (
    DELETE_EVERYTHING,
    create_constraints,
    create_graph_driver,
)
from app.knowledge.vector_writer import ChunkIndex
from app.llm.ollama_client import OllamaClient
from app.main import create_app
from app.retrieval.model_service_client import ModelServiceClient
from app.retrieval.vector_search import ChunkSearch
from scripts.seed_hierarchy import insert_hierarchy, read_hierarchy
from tests.fake_model_service import FakeModelService
from tests.github_replies import FakeGitHub
from tests.recording_channel import RecordingChannel
from tests.recording_producer import RecordingProducer

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"
DEMO_SEED_FILE = Path(__file__).resolve().parents[3] / "data" / "seed" / "hierarchy.toml"
# Tests use their own Redis database and empty it, so a running server's refresh tokens survive.
TEST_REDIS_DATABASE = 15
# Tests delete their Qdrant collection, so they use one beside the app's.
TEST_COLLECTION = "chunks_test"
# Tests empty the graph, and Neo4j Community has only one, so they use a server of their own:
# docker compose --profile tests up -d --wait neo4j-test
TEST_NEO4J_URI = "bolt://localhost:7688"
# Nothing listens on this port.
CLOSED_NEO4J_URI = "bolt://localhost:1"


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
async def session_factory(
    migrated_database_url: URL,
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Sessions that share one connection, whose transaction is rolled back after the test."""
    engine = create_async_engine(migrated_database_url)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        # Commits inside a test only release a savepoint, so the rollback below undoes everything.
        # Objects keep their values after a commit, as in the app's sessions (app/db/session.py).
        yield async_sessionmaker(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        await transaction.rollback()
    await engine.dispose()


@pytest.fixture
async def session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """The test's session; a worker that the test runs opens its own from session_factory."""
    async with session_factory() as session:
        yield session


@pytest.fixture
async def demo_users(session: AsyncSession) -> dict[str, User]:
    """Load the demo hierarchy from data/seed/hierarchy.toml and return its users by first name."""
    await insert_hierarchy(session, read_hierarchy(DEMO_SEED_FILE))
    users = await session.scalars(select(User))
    return {user.full_name.split()[0]: user for user in users}


@pytest.fixture
async def demo_teams(session: AsyncSession, demo_users: dict[str, User]) -> dict[str, Team]:
    """The demo hierarchy's teams by name; demo_users loads the hierarchy first."""
    return {team.name: team for team in await session.scalars(select(Team))}


@pytest.fixture
async def demo_departments(
    session: AsyncSession, demo_users: dict[str, User]
) -> dict[str, Department]:
    """The demo hierarchy's departments by name; demo_users loads the hierarchy first."""
    departments = await session.scalars(select(Department))
    return {department.name: department for department in departments}


@pytest.fixture
async def demo_projects(
    session: AsyncSession, demo_users: dict[str, User], demo_teams: dict[str, Team]
) -> dict[str, Project]:
    """A project in each of three teams, with one team member as its project member, by name."""
    projects = {}
    for team_name, project_name, member_name in (
        ("Platform", "Deploy Pipeline", "Rohan"),
        ("Payments", "Payment Gateway", "Vikram"),
        ("Analytics", "Sales Dashboard", "Karan"),
    ):
        member = demo_users[member_name]
        project = Project(team_id=demo_teams[team_name].id, name=project_name, created_by=member.id)
        session.add(project)
        await session.flush()
        session.add(ProjectMember(project_id=project.id, user_id=member.id))
        projects[project_name] = project
    await session.flush()
    return projects


@pytest.fixture
async def linked_repositories(
    session: AsyncSession, demo_projects: dict[str, Project]
) -> dict[str, Repository]:
    """One repository linked to each demo project, by project name."""
    repositories = {}
    for github_id, (project_name, project) in enumerate(demo_projects.items(), start=1):
        name = project_name.lower().replace(" ", "-")
        repository = Repository(
            github_id=github_id,
            owner="technova",
            name=name,
            url=f"https://github.com/technova/{name}",
            default_branch="main",
            is_archived=False,
            stars=0,
            size_kb=100,
        )
        session.add(repository)
        await session.flush()
        session.add(ProjectRepository(project_id=project.id, repository_id=repository.id))
        repositories[project_name] = repository
    await session.flush()
    return repositories


@pytest.fixture
def auth_header() -> Callable[[User], dict[str, str]]:
    """Return a function that builds a user's Authorization header, as if they had signed in."""
    secret_key = get_settings().jwt_secret_key.get_secret_value()

    def build_auth_header(user: User) -> dict[str, str]:
        return {"Authorization": f"Bearer {create_access_token(user.id, secret_key)}"}

    return build_auth_header


@pytest.fixture
async def redis() -> AsyncIterator[Redis]:
    redis_url = urlsplit(Settings().redis_url)._replace(path=f"/{TEST_REDIS_DATABASE}").geturl()
    redis_client = Redis.from_url(redis_url)
    await redis_client.flushdb()
    yield redis_client
    await redis_client.flushdb()
    await redis_client.aclose()


@pytest.fixture
def model_service() -> FakeModelService:
    """Stands in for the model service and keeps the texts that were embedded."""
    return FakeModelService()


@pytest.fixture(scope="session")
def qdrant_url() -> Iterator[str]:
    """The address of Qdrant, which has no test collection when a run starts and when it ends."""
    qdrant = QdrantClient(url=Settings().qdrant_url)
    qdrant.delete_collection(TEST_COLLECTION)
    yield Settings().qdrant_url
    qdrant.delete_collection(TEST_COLLECTION)
    qdrant.close()


@pytest.fixture
async def chunk_index(
    qdrant_url: str, model_service: FakeModelService
) -> AsyncIterator[ChunkIndex]:
    """An empty search index in the test collection, which the first test creates."""
    qdrant = AsyncQdrantClient(url=qdrant_url)
    transport = MockTransport(model_service.answer)
    async with ModelServiceClient("http://model-service.test", transport) as client:
        chunk_index = ChunkIndex(qdrant, client, TEST_COLLECTION)
        await chunk_index.create_if_missing()
        # A filter without conditions matches every point. Creating the collection for each test
        # would take almost a second every time.
        await qdrant.delete(TEST_COLLECTION, models.Filter())
        yield chunk_index
    await qdrant.close()


async def prepare_graph(settings: Settings) -> None:
    async with create_graph_driver(settings) as graph:
        # Fails at once when the server is not running; the queries would try for 30 seconds.
        await graph.verify_connectivity()
        await create_constraints(graph)


@pytest.fixture(scope="session")
def neo4j_settings() -> Settings:
    """The settings of the tests' Neo4j, which has the constraints that the index-worker creates."""
    settings = Settings(neo4j_uri=TEST_NEO4J_URI)
    asyncio.run(prepare_graph(settings))
    return settings


@pytest.fixture
async def graph(neo4j_settings: Settings) -> AsyncIterator[AsyncDriver]:
    """A knowledge graph that holds nothing yet."""
    async with create_graph_driver(neo4j_settings) as graph:
        await graph.execute_query(DELETE_EVERYTHING)
        yield graph


@pytest.fixture
async def unreachable_graph() -> AsyncIterator[AsyncDriver]:
    """A knowledge graph whose server does not answer, and is not asked a second time."""
    async with AsyncGraphDatabase.driver(CLOSED_NEO4J_URI, max_transaction_retry_time=0) as graph:
        yield graph


@pytest.fixture
def connect(
    session_factory: async_sessionmaker[AsyncSession], graph: AsyncDriver, chunk_index: ChunkIndex
) -> Callable[[OllamaClient], Connections]:
    """Return a function that connects the answer workflow to the test's data and to a model."""
    one_at_a_time = asyncio.Lock()

    @asynccontextmanager
    async def create_session() -> AsyncIterator[AsyncSession]:
        # The sessions of a test share one connection, which does one thing at a time.
        await one_at_a_time.acquire()
        async with session_factory() as session:
            yield session
        # After a failure the others wait until they are cancelled. Cancelling them in the middle
        # of a query would break the connection.
        one_at_a_time.release()

    search = ChunkSearch(chunk_index.qdrant, chunk_index.model_service, chunk_index.collection)
    return lambda ollama: Connections(create_session, graph, search, ollama)


@pytest.fixture
def producer() -> RecordingProducer:
    """Keeps the events that the app or a worker sends, for the test to read."""
    return RecordingProducer()


@pytest.fixture
def status_channel(redis: Redis) -> RecordingChannel:
    """Keeps the repositories whose sync status the app or a worker announces, for the test."""
    return RecordingChannel(redis)


@pytest.fixture
def app(
    session: AsyncSession,
    redis: Redis,
    producer: RecordingProducer,
    status_channel: RecordingChannel,
) -> FastAPI:
    """The app, whose requests use the test's database session, Redis, producer and channel."""
    app = create_app()
    app.dependency_overrides[get_session] = lambda: session
    # An edit's copy in the graph takes a tenth of a second, so only the tests about it make one.
    app.dependency_overrides[get_edit_session] = lambda: session
    app.dependency_overrides[get_redis] = lambda: redis
    app.dependency_overrides[get_event_producer] = lambda: producer
    app.dependency_overrides[get_status_channel] = lambda: status_channel
    return app


@pytest.fixture
def fake_github(app: FastAPI) -> FakeGitHub:
    """Make the app's GitHub requests go to a FakeGitHub, which the test sets the reply of."""
    fake = FakeGitHub()

    async def get_fake_github_client() -> AsyncIterator[GitHubClient]:
        async with GitHubClient("test-token", transport=MockTransport(fake.answer)) as github:
            yield github

    app.dependency_overrides[get_github_client] = get_fake_github_client
    return fake


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    """An HTTP client that sends its requests straight to the app, with no network in between."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
