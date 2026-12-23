"""Add the demo projects of a TOML seed file and link their repositories (SRS 6.4, D-51).

Run from the backend folder, after the hierarchy seed and with Kafka running:
    uv run python -m scripts.seed_demo_projects ../data/seed/projects.toml
"""

import argparse
import asyncio
import tomllib
from pathlib import Path
from typing import Annotated

from pydantic import Field, ValidationError, field_validator
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.field_types import Description, Email, Name, Percentage
from app.auth.access_scope import AccessScope, resolve_access_scope
from app.config import Settings
from app.db.models import Project, ProjectStatus, SyncReason, User
from app.db.repositories.hierarchy import list_teams
from app.db.repositories.hierarchy_edits import EditConflict, EditNotAllowed, NotInScope
from app.db.repositories.project_edits import add_project_member, create_project
from app.db.repositories.projects import (
    list_project_members,
    list_project_repositories,
    list_projects,
)
from app.db.repositories.repository_links import RepositoryNotLinkable, link_repository
from app.db.session import create_database_engine, create_session_factory
from app.events.producer import EventProducer
from app.events.sync_requests import request_sync
from app.events.sync_status import SyncStatusChannel
from app.github.client import (
    GitHubClient,
    GitHubRequestFailed,
    GitHubTokenMissing,
    create_github_client,
)
from app.github.rate_limit import RateLimitExhausted
from app.github.repository_url import parse_repository_url
from scripts.seed_hierarchy import SeedFileInvalid, SeedModel


class SeedNotApplicable(Exception):
    """The seed file names a person the database does not have, or has in another team."""


# Each project and link is saved as it is made, so after any of these a second run adds the rest.
FAILURES = (
    SeedFileInvalid,
    SeedNotApplicable,
    EditConflict,
    EditNotAllowed,
    NotInScope,
    RepositoryNotLinkable,
    GitHubRequestFailed,
    GitHubTokenMissing,
    RateLimitExhausted,
)


class ProjectSeed(SeedModel):
    team: Name
    name: Name
    description: Description
    declared_status: ProjectStatus
    declared_progress: Percentage | None = None
    members: Annotated[list[Email], Field(min_length=1)]
    repositories: Annotated[list[str], Field(min_length=1)]

    @field_validator("repositories")
    @classmethod
    def check_repository_urls(cls, urls: list[str]) -> list[str]:
        for url in urls:
            parse_repository_url(url)
        return urls


class ProjectsSeed(SeedModel):
    projects: list[ProjectSeed]


def read_projects(seed_file: Path) -> list[ProjectSeed]:
    """Parse and check the seed file, raising SeedFileInvalid with every problem found."""
    try:
        content = tomllib.loads(seed_file.read_text(encoding="utf-8"))
        return ProjectsSeed.model_validate(content).projects
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as error:
        raise SeedFileInvalid(str(error)) from error


async def seed_project(
    session: AsyncSession,
    github: GitHubClient,
    producer: EventProducer,
    status_channel: SyncStatusChannel,
    project_seed: ProjectSeed,
) -> list[str]:
    """Add what the database lacks of the project and return the repositories linked now."""
    # Everything happens in the first member's scope, so the seed can do no more than that
    # person could through the API.
    creator = await find_person(session, project_seed.members[0])
    scope = await resolve_access_scope(session, creator)
    project = await find_or_add_project(session, scope, project_seed)
    await add_missing_members(session, scope, project, project_seed)
    await session.commit()

    linked_before = {
        f"{repository.owner}/{repository.name}".lower()
        for repository in await list_project_repositories(session, scope, project.id)
    }
    linked_now = []
    for url in project_seed.repositories:
        reference = parse_repository_url(url)
        # GitHub ignores letter case in owner and repository names.
        if reference.full_name.lower() in linked_before:
            continue
        repository = await link_repository(session, scope, github, project.id, reference)
        await request_sync(session, producer, status_channel, repository, SyncReason.LINKED)
        linked_now.append(reference.full_name)
    return linked_now


async def find_person(session: AsyncSession, email: str) -> User:
    person = await session.scalar(select(User).where(User.email == email))
    if person is None:
        raise SeedNotApplicable(f"no user has the email {email}; load the hierarchy seed first")
    return person


async def find_or_add_project(
    session: AsyncSession, scope: AccessScope, project_seed: ProjectSeed
) -> Project:
    """Return the team's project of this name unchanged, or add it."""
    team_ids = {team.name: team.id for team in await list_teams(session, scope)}
    if project_seed.team not in team_ids:
        raise SeedNotApplicable(f"{project_seed.members[0]} is not in the team {project_seed.team}")
    team_id = team_ids[project_seed.team]
    for project in await list_projects(session, scope):
        if project.team_id == team_id and project.name == project_seed.name:
            return project
    return await create_project(
        session,
        scope,
        team_id=team_id,
        name=project_seed.name,
        description=project_seed.description,
        declared_status=project_seed.declared_status,
        declared_progress=project_seed.declared_progress,
    )


async def add_missing_members(
    session: AsyncSession, scope: AccessScope, project: Project, project_seed: ProjectSeed
) -> None:
    members = await list_project_members(session, scope, project.id)
    current_emails = {member.email for member in members}
    for email in project_seed.members:
        if email not in current_emails:
            person = await find_person(session, email)
            await add_project_member(session, scope, project.id, person.id)


async def seed_projects(settings: Settings, project_seeds: list[ProjectSeed]) -> None:
    engine = create_database_engine(settings)
    try:
        async with (
            create_session_factory(engine)() as session,
            create_github_client(settings) as github,
            EventProducer(settings.kafka_bootstrap_servers) as producer,
            Redis.from_url(settings.redis_url) as redis,
        ):
            status_channel = SyncStatusChannel(redis)
            for project_seed in project_seeds:
                linked_now = await seed_project(
                    session, github, producer, status_channel, project_seed
                )
                result = f"linked {', '.join(linked_now)}" if linked_now else "nothing to link"
                print(f"{project_seed.team}, {project_seed.name}: {result}")
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Add the demo projects and link their repositories."
    )
    parser.add_argument("seed_file", type=Path, help="for example ../data/seed/projects.toml")
    arguments = parser.parse_args()
    try:
        asyncio.run(seed_projects(Settings(), read_projects(arguments.seed_file)))
    except FAILURES as error:
        raise SystemExit(f"Stopped: {error}") from None


if __name__ == "__main__":
    main()
