"""Search the repositories as a demo person and print the files and lines found (FR-36, D-56).

Run from the backend folder, with the data services and the model service running:
    uv run python -m scripts.search_as_user rohan.das@technova.test "How does login work?"
"""

import argparse
import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from qdrant_client import AsyncQdrantClient
from qdrant_client.http.exceptions import ApiException
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import resolve_access_scope
from app.config import Settings
from app.db.repositories.projects import list_repositories
from app.db.session import create_database_engine, create_session_factory
from app.retrieval.model_service_client import ModelServiceClient, ModelServiceFailed
from app.retrieval.vector_search import ChunkSearch, FoundChunk
from scripts.seed_demo_projects import SeedNotApplicable, find_person

SHOWN_CHUNKS = 10


class QdrantFailed(Exception):
    """Qdrant does not answer, or lacks the collection that the index-worker creates."""


# A database that does not answer raises an OSError.
FAILURES = (SeedNotApplicable, ModelServiceFailed, QdrantFailed, OSError)


@asynccontextmanager
async def open_search(settings: Settings) -> AsyncIterator[tuple[AsyncSession, ChunkSearch]]:
    """Give a database session and the search in the collection that the index-worker fills."""
    engine = create_database_engine(settings)
    qdrant = AsyncQdrantClient(url=settings.qdrant_url)
    try:
        async with (
            create_session_factory(engine)() as session,
            ModelServiceClient(settings.model_service_url) as model_service,
        ):
            yield session, ChunkSearch(qdrant, model_service)
    except ApiException as error:
        raise QdrantFailed(f"Qdrant at {settings.qdrant_url} failed: {error}") from error
    finally:
        await qdrant.close()
        await engine.dispose()


def describe_location(found: FoundChunk) -> str:
    """Name a chunk's repository, file and lines, and the functions or headings in them."""
    chunk = found.chunk
    location = f"{found.repository_name} {chunk.path}"
    if chunk.start_line is not None:
        location += f", lines {chunk.start_line} to {chunk.end_line}"
    names = chunk.header.partition("\n")[2]
    return f"{location}: {names}" if names else location


async def search(settings: Settings, email: str, question: str) -> None:
    async with open_search(settings) as (session, chunk_search):
        scope = await resolve_access_scope(session, await find_person(session, email))
        repositories = await list_repositories(session, scope)
        found = await chunk_search.find_chunks(session, scope, question, SHOWN_CHUNKS)
    print(f"Repositories that {email} may see: {len(repositories)}")
    for place, result in enumerate(found, start=1):
        print(f"{place:2}. {describe_location(result)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Search the repositories that a person may see.")
    parser.add_argument("email", help="for example rohan.das@technova.test")
    parser.add_argument("question")
    arguments = parser.parse_args()
    try:
        asyncio.run(search(Settings(), arguments.email, arguments.question))
    except FAILURES as error:
        raise SystemExit(f"Stopped: {error}") from None


if __name__ == "__main__":
    main()
