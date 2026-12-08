"""Edits to departments and teams, and the lookups and checks that every hierarchy edit shares."""

from collections.abc import Mapping
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import AccessScope, require_scope
from app.auth.edit_rights import can_manage_department, can_manage_organization
from app.db.models import Department, Organization, Role, Team, User
from app.db.repositories.hierarchy import get_department, get_team, get_user


class NotInScope(Exception):
    """The item is outside the user's scope or does not exist; both get the same reply."""


class EditNotAllowed(Exception):
    """The user can see the item, but their role may not make this change (FR-54)."""


class EditConflict(Exception):
    """The change does not fit the stored data, such as a second user with the same email."""


# The unique rules an edit can break, by the names the naming convention gives them.
CONFLICT_MESSAGES = {
    "uq_departments_organization_id_name": "A department with this name already exists",
    "uq_teams_department_id_name": "This department already has a team with this name",
    "uq_users_email": "A user with this email already exists",
    "uq_users_github_username": "A user with this GitHub username already exists",
    "pk_user_commit_identities": "One of these commit emails belongs to another user",
    "uq_users_active_department_head": "This department already has an active head",
    "uq_projects_team_id_name": "This team already has a project with this name",
    "pk_project_members": "This person is already a member of the project",
    "pk_project_repositories": "This repository is already linked to the project",
}


async def create_department(session: AsyncSession, scope: AccessScope, name: str) -> Department:
    """Add a department; only the Org Manager may."""
    require_scope(scope)
    if not can_manage_organization(scope):
        raise EditNotAllowed("Only the Org Manager can add departments")
    # The database holds one organization (D-30).
    organization_id = (await session.execute(select(Organization.id))).scalar_one()
    department = Department(organization_id=organization_id, name=name)
    session.add(department)
    await save(session)
    return department


async def rename_department(
    session: AsyncSession, scope: AccessScope, department_id: int, name: str
) -> Department:
    """Rename a department; only the Org Manager may."""
    department = await find_department(session, scope, department_id)
    if not can_manage_organization(scope):
        raise EditNotAllowed("Only the Org Manager can rename departments")
    department.name = name
    await save(session)
    return department


async def create_team(
    session: AsyncSession, scope: AccessScope, *, department_id: int, name: str, supervisor_id: int
) -> Team:
    """Add a team; the Org Manager and the head of its department may."""
    department = await find_department(session, scope, department_id)
    check_team_rights(scope, department.id)
    supervisor = await find_supervisor(session, scope, supervisor_id, department.id)
    team = Team(department_id=department.id, name=name, supervisor_id=supervisor.id)
    session.add(team)
    await save(session)
    return team


async def update_team(
    session: AsyncSession, scope: AccessScope, team_id: int, changes: Mapping[str, Any]
) -> Team:
    """Rename a team or give it another supervisor; the Org Manager and the head may."""
    team = await find_team(session, scope, team_id)
    check_team_rights(scope, team.department_id)
    if "supervisor_id" in changes:
        supervisor_id = changes["supervisor_id"]
        supervisor = await find_supervisor(session, scope, supervisor_id, team.department_id)
        team.supervisor_id = supervisor.id
    if "name" in changes:
        team.name = changes["name"]
    await save(session)
    return team


def check_team_rights(scope: AccessScope, department_id: int) -> None:
    if not can_manage_department(scope, department_id):
        raise EditNotAllowed("Only the Org Manager and the department head can add or change teams")


async def find_department(
    session: AsyncSession, scope: AccessScope, department_id: int
) -> Department:
    department = await get_department(session, scope, department_id)
    if department is None:
        raise NotInScope("Department not found")
    return department


async def find_team(session: AsyncSession, scope: AccessScope, team_id: int) -> Team:
    team = await get_team(session, scope, team_id)
    if team is None:
        raise NotInScope("Team not found")
    return team


async def find_user(session: AsyncSession, scope: AccessScope, user_id: int) -> User:
    user = await get_user(session, scope, user_id)
    if user is None:
        raise NotInScope("User not found")
    return user


async def find_supervisor(
    session: AsyncSession, scope: AccessScope, supervisor_id: int, department_id: int
) -> User:
    supervisor = await find_user(session, scope, supervisor_id)
    is_active_supervisor_here = (
        supervisor.role is Role.SUPERVISOR
        and supervisor.department_id == department_id
        and supervisor.is_active
    )
    if not is_active_supervisor_here:
        raise EditConflict(f"{supervisor.full_name} is not an active supervisor of this department")
    return supervisor


async def save(session: AsyncSession) -> None:
    """Send the changes to the database, turning a broken unique rule into EditConflict."""
    try:
        await session.flush()
    except IntegrityError as error:
        message = CONFLICT_MESSAGES.get(broken_constraint(error) or "")
        if message is None:
            raise
        raise EditConflict(message) from error


def broken_constraint(error: IntegrityError) -> str | None:
    # SQLAlchemy wraps the asyncpg error, and the asyncpg error names the constraint.
    asyncpg_error = error.orig.__cause__ if error.orig is not None else None
    constraint_name: str | None = getattr(asyncpg_error, "constraint_name", None)
    return constraint_name
