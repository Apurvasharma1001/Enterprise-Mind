"""Adding and changing projects and their members (FR-05, FR-07, FR-09)."""

from collections.abc import Mapping
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import AccessScope
from app.auth.edit_rights import can_edit_project
from app.db.models import Project, ProjectMember, ProjectStatus, Role, User
from app.db.repositories.hierarchy_edits import (
    EditConflict,
    EditNotAllowed,
    NotInScope,
    find_team,
    find_user,
    save,
)
from app.db.repositories.projects import belongs_to_project, get_project


async def create_project(
    session: AsyncSession,
    scope: AccessScope,
    *,
    team_id: int,
    name: str,
    description: str | None,
    declared_status: ProjectStatus,
    declared_progress: int | None,
) -> Project:
    """Add a project to a team in scope; a member who adds one becomes its first member."""
    team = await find_team(session, scope, team_id)
    project = Project(
        team_id=team.id,
        name=name,
        description=description,
        declared_status=declared_status,
        declared_progress=declared_progress,
        created_by=scope.user_id,
    )
    session.add(project)
    await save(session)
    # Only members of the team can be project members (FR-07), so a manager who adds a project
    # does not join it; they can change it anyway.
    if scope.role is Role.MEMBER:
        session.add(ProjectMember(project_id=project.id, user_id=scope.user_id))
        await save(session)
    return project


async def update_project(
    session: AsyncSession, scope: AccessScope, project_id: int, changes: Mapping[str, Any]
) -> Project:
    """Change a project's name, description, declared status or declared progress."""
    project = await find_editable_project(session, scope, project_id)
    for field_name, value in changes.items():
        setattr(project, field_name, value)
    await save(session)
    return project


async def add_project_member(
    session: AsyncSession, scope: AccessScope, project_id: int, user_id: int
) -> User:
    """Add an active member of the project's team to the project."""
    project = await find_editable_project(session, scope, project_id)
    user = await find_user(session, scope, user_id)
    in_project_team = user.role is Role.MEMBER and user.team_id == project.team_id
    if not (in_project_team and user.is_active):
        raise EditConflict(f"{user.full_name} is not an active member of the project's team")
    session.add(ProjectMember(project_id=project.id, user_id=user.id))
    await save(session)
    return user


async def remove_project_member(
    session: AsyncSession, scope: AccessScope, project_id: int, user_id: int
) -> None:
    """Take someone off the project; they stay in the team."""
    project = await find_editable_project(session, scope, project_id)
    membership = await session.get(ProjectMember, (project.id, user_id))
    if membership is None:
        raise NotInScope("Project member not found")
    await session.delete(membership)
    await save(session)


async def leave_projects_of_other_teams(session: AsyncSession, user: User) -> None:
    """Remove the user from projects outside their team, after a move or a change of role."""
    # Project members are members of the project's team (FR-07); a move ends the old memberships.
    other_projects = select(Project.id).where(Project.team_id.is_distinct_from(user.team_id))
    await session.execute(
        delete(ProjectMember).where(
            ProjectMember.user_id == user.id, ProjectMember.project_id.in_(other_projects)
        )
    )


async def find_project(session: AsyncSession, scope: AccessScope, project_id: int) -> Project:
    project = await get_project(session, scope, project_id)
    if project is None:
        raise NotInScope("Project not found")
    return project


async def find_editable_project(
    session: AsyncSession, scope: AccessScope, project_id: int
) -> Project:
    project = await find_project(session, scope, project_id)
    is_project_member = await belongs_to_project(session, scope, project.id)
    if not can_edit_project(scope, project.team_id, is_project_member):
        raise EditNotAllowed(
            "Only the project's members and the managers of its team can change it"
        )
    return project
