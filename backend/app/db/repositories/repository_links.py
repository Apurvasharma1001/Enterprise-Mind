"""Linking public GitHub repositories to projects (FR-06, FR-11)."""

from dataclasses import asdict

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import AccessScope
from app.db.models import ProjectRepository, Repository
from app.db.repositories.hierarchy_edits import NotInScope, save
from app.db.repositories.project_edits import find_editable_project
from app.db.repositories.projects import get_project_repository
from app.github.client import GitHubClient, RepositoryNotFound, RepositoryNotPublic
from app.github.repository_facts import RepositoryDetails
from app.github.repository_url import RepositoryReference

# FR-11 caps the size of a repository the workers clone and analyse.
MAX_REPOSITORY_SIZE_MB = 300
# GitHub reports a repository's size in kilobytes.
MAX_REPOSITORY_SIZE_KB = MAX_REPOSITORY_SIZE_MB * 1024


class RepositoryNotLinkable(Exception):
    """GitHub has no public repository at the address, or it is larger than the cap."""


async def link_repository(
    session: AsyncSession,
    scope: AccessScope,
    github: GitHubClient,
    project_id: int,
    repository: RepositoryReference,
) -> Repository:
    """Link a public GitHub repository to a project the user may change."""
    # The rights check comes first, so a request the user may not make costs no GitHub budget.
    project = await find_editable_project(session, scope, project_id)
    details = await read_linkable_details(github, repository)
    repository_id = await store_repository(session, details)
    session.add(ProjectRepository(project_id=project.id, repository_id=repository_id))
    await save(session)
    return await find_linked_repository(session, scope, project.id, repository_id)


async def unlink_repository(
    session: AsyncSession, scope: AccessScope, project_id: int, repository_id: int
) -> None:
    """Take the repository off the project; its row stays for the other projects that link it."""
    project = await find_editable_project(session, scope, project_id)
    link = await session.get(ProjectRepository, (project.id, repository_id))
    if link is None:
        raise NotInScope("Repository not found")
    await session.delete(link)
    await save(session)


async def read_linkable_details(
    github: GitHubClient, repository: RepositoryReference
) -> RepositoryDetails:
    try:
        details = await github.get_repository(repository)
    except (RepositoryNotFound, RepositoryNotPublic) as error:
        # GitHub answers 404 for a private repository the token cannot see, so the two cases
        # get one message.
        raise RepositoryNotLinkable(
            f"GitHub has no public repository at {repository.full_name}"
        ) from error
    if details.size_kb > MAX_REPOSITORY_SIZE_KB:
        raise RepositoryNotLinkable(
            f"{repository.full_name} is larger than the {MAX_REPOSITORY_SIZE_MB} MB limit"
        )
    return details


async def store_repository(session: AsyncSession, details: RepositoryDetails) -> int:
    # One row per GitHub repository, however many projects link it. Linking it again refreshes
    # the facts, and ON CONFLICT keeps two links that arrive together from adding two rows.
    facts = asdict(details)
    statement = (
        insert(Repository)
        .values(facts)
        .on_conflict_do_update(index_elements=[Repository.github_id], set_=facts)
        .returning(Repository.id)
    )
    repository_id: int = (await session.execute(statement)).scalar_one()
    return repository_id


async def find_linked_repository(
    session: AsyncSession, scope: AccessScope, project_id: int, repository_id: int
) -> Repository:
    repository = await get_project_repository(session, scope, project_id, repository_id)
    if repository is None:
        raise NotInScope("Repository not found")
    return repository
