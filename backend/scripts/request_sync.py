"""Ask the workers to sync one linked repository or every linked repository (D-42).

Run from the backend folder, with Kafka running:
    uv run python -m scripts.request_sync octocat/Hello-World
    uv run python -m scripts.request_sync --all
"""

import argparse
import asyncio

from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models import ProjectRepository, Repository, SyncReason
from app.db.session import create_database_engine, create_session_factory
from app.events.producer import EventProducer
from app.events.sync_requests import request_sync
from app.events.sync_status import SyncStatusChannel


async def find_linked_repositories(
    session: AsyncSession, full_name: str | None
) -> list[Repository]:
    """The repositories that a project links, or only the one named owner/name."""
    statement = select(Repository).where(Repository.id.in_(select(ProjectRepository.repository_id)))
    if full_name is not None:
        owner, _, name = full_name.partition("/")
        # GitHub ignores letter case in owner and repository names.
        statement = statement.where(
            func.lower(Repository.owner) == owner.lower(),
            func.lower(Repository.name) == name.lower(),
        )
    return list(await session.scalars(statement.order_by(Repository.id)))


async def request_syncs(settings: Settings, full_name: str | None) -> list[str]:
    """Request a sync of each repository found and describe its sync status afterwards."""
    engine = create_database_engine(settings)
    try:
        async with (
            create_session_factory(engine)() as session,
            EventProducer(settings.kafka_bootstrap_servers) as producer,
            Redis.from_url(settings.redis_url) as redis,
        ):
            status_channel = SyncStatusChannel(redis)
            repositories = await find_linked_repositories(session, full_name)
            for repository in repositories:
                await request_sync(session, producer, status_channel, repository, SyncReason.RESYNC)
            return [
                f"{repository.owner}/{repository.name}: {repository.sync_status}"
                for repository in repositories
            ]
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask the workers to sync linked repositories.")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("repository", nargs="?", help="owner/name of one linked repository")
    target.add_argument("--all", action="store_true", help="every linked repository")
    arguments = parser.parse_args()
    lines = asyncio.run(request_syncs(Settings(), arguments.repository))
    if not lines:
        raise SystemExit("No linked repository found")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
