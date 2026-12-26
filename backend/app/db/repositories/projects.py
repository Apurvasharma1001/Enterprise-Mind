"""Scoped reads of projects, their members and their repositories.

A project is visible to whoever sees its team, and a repository through the projects that link it.
"""

from collections.abc import Collection, Sequence

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import AccessScope, require_scope
from app.db.models import Project, ProjectMember, ProjectRepository, Repository, User


async def list_projects(session: AsyncSession, scope: AccessScope) -> Sequence[Project]:
    """List the projects of the teams in scope."""
    require_scope(scope)
    query = select(Project).where(Project.team_id.in_(scope.team_ids)).order_by(Project.name)
    return (await session.scalars(query)).all()


async def get_project(session: AsyncSession, scope: AccessScope, project_id: int) -> Project | None:
    """Return the project, or None when it is outside the scope or does not exist."""
    require_scope(scope)
    query = select(Project).where(Project.id == project_id, Project.team_id.in_(scope.team_ids))
    return await session.scalar(query)


async def list_project_members(
    session: AsyncSession, scope: AccessScope, project_id: int
) -> Sequence[User]:
    """List the project's members, or nothing when the project is outside the scope."""
    require_scope(scope)
    query = (
        select(User)
        .join(ProjectMember, ProjectMember.user_id == User.id)
        .join(Project, Project.id == ProjectMember.project_id)
        .where(Project.id == project_id, Project.team_id.in_(scope.team_ids))
        .order_by(User.full_name)
    )
    return (await session.scalars(query)).all()


async def belongs_to_project(session: AsyncSession, scope: AccessScope, project_id: int) -> bool:
    """Tell whether the signed-in user is a member of the project."""
    require_scope(scope)
    membership = await session.get(ProjectMember, (project_id, scope.user_id))
    return membership is not None


async def list_project_repositories(
    session: AsyncSession, scope: AccessScope, project_id: int
) -> Sequence[Repository]:
    """List the repositories linked to the project, or nothing when it is outside the scope."""
    require_scope(scope)
    query = (
        linked_repositories(scope)
        .where(ProjectRepository.project_id == project_id)
        .order_by(Repository.owner, Repository.name)
    )
    return (await session.scalars(query)).all()


async def get_project_repository(
    session: AsyncSession, scope: AccessScope, project_id: int, repository_id: int
) -> Repository | None:
    """Return a repository linked to the project, or None when it is not linked or not in scope."""
    require_scope(scope)
    query = linked_repositories(scope).where(
        ProjectRepository.project_id == project_id, Repository.id == repository_id
    )
    return await session.scalar(query)


async def list_repositories(
    session: AsyncSession, scope: AccessScope, project_ids: Collection[int] | None = None
) -> Sequence[Repository]:
    """List the repositories linked to the projects in scope, or only to some of them, each once."""
    require_scope(scope)
    # The join gives a row for every project in scope that links the repository; DISTINCT keeps one.
    query = linked_repositories(scope).distinct().order_by(Repository.owner, Repository.name)
    if project_ids is not None:
        query = query.where(Project.id.in_(project_ids))
    return (await session.scalars(query)).all()


async def get_repository(
    session: AsyncSession, scope: AccessScope, repository_id: int
) -> Repository | None:
    """Return the repository, or None when no project in scope links it or it does not exist."""
    require_scope(scope)
    query = linked_repositories(scope).where(Repository.id == repository_id).distinct()
    return await session.scalar(query)


def linked_repositories(scope: AccessScope) -> Select[Repository]:
    # The join of SRS 3.5: repository, then the projects that link it, then their teams.
    return (
        select(Repository)
        .join(ProjectRepository, ProjectRepository.repository_id == Repository.id)
        .join(Project, Project.id == ProjectRepository.project_id)
        .where(Project.team_id.in_(scope.team_ids))
    )
