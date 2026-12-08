"""Scoped reads of projects and their members: a project is visible to whoever sees its team."""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import AccessScope, require_scope
from app.db.models import Project, ProjectMember, User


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
