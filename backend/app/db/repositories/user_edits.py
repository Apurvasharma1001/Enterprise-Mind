"""Adding and changing people: their details, their position and whether they are active."""

from collections.abc import Mapping
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import AccessScope, require_scope
from app.auth.edit_rights import can_manage_organization, can_manage_position
from app.db.models import Role, User
from app.db.repositories.hierarchy import list_supervised_team_names
from app.db.repositories.hierarchy_edits import (
    EditConflict,
    EditNotAllowed,
    find_department,
    find_team,
    find_user,
    save,
)
from app.db.repositories.project_edits import leave_projects_of_other_teams
from app.knowledge.contributor_links import link_contributors

NOT_ALLOWED_FOR_ROLE = {
    Role.MEMBER: (
        "Only the Org Manager, the department head and the team's supervisor"
        " can add or change members"
    ),
    Role.SUPERVISOR: "Only the Org Manager and the department head can add or change supervisors",
    Role.DEPARTMENT_HEAD: "Only the Org Manager can add or change department heads",
    Role.ORG_MANAGER: "Only the Org Manager can change the Org Manager's account",
}
USER_DETAILS = ("email", "full_name", "github_username", "is_active")


async def create_user(
    session: AsyncSession,
    scope: AccessScope,
    *,
    email: str,
    full_name: str,
    github_username: str | None,
    role: Role,
    team_id: int | None,
    department_id: int | None,
) -> User:
    """Add a person; who may depends on the role and position (FR-54)."""
    # The team or department lookup checks the scope, but a position with neither (the Org
    # Manager's) has no lookup, so the scope is checked here first.
    require_scope(scope)
    await check_position_rights(session, scope, role, team_id, department_id)
    user = User(
        email=email,
        full_name=full_name,
        github_username=github_username,
        role=role,
        team_id=team_id,
        department_id=department_id,
    )
    session.add(user)
    await save(session)
    if github_username is not None:
        # Repositories already analysed can hold commits from this login's noreply address.
        await link_contributors(session)
    return user


async def update_user(
    session: AsyncSession, scope: AccessScope, user_id: int, changes: Mapping[str, Any]
) -> User:
    """Change a person's details, position or active status, if the user manages them."""
    user = await find_user(session, scope, user_id)
    await check_position_rights(session, scope, user.role, user.team_id, user.department_id)
    if "role" in changes:
        await check_position_change(session, scope, user, changes)
    if changes.get("is_active") is False:
        await check_deactivation(session, scope, user)
    apply_user_changes(user, changes)
    await save(session)
    if "github_username" in changes:
        await link_contributors(session)
    if "role" in changes:
        await leave_projects_of_other_teams(session, user)
    return user


def apply_user_changes(user: User, changes: Mapping[str, Any]) -> None:
    if "role" in changes:
        # A position is replaced as a whole, so a team or department left out becomes empty.
        user.role = changes["role"]
        user.team_id = changes.get("team_id")
        user.department_id = changes.get("department_id")
    for name in USER_DETAILS:
        if name in changes:
            setattr(user, name, changes[name])


async def check_position_rights(
    session: AsyncSession,
    scope: AccessScope,
    role: Role,
    team_id: int | None,
    department_id: int | None,
) -> None:
    """Raise unless the team or department is in scope and the user may manage this position."""
    if team_id is not None:
        await find_team(session, scope, team_id)
    if department_id is not None:
        await find_department(session, scope, department_id)
    if not can_manage_position(scope, role, team_id, department_id):
        raise EditNotAllowed(NOT_ALLOWED_FOR_ROLE[role])


async def check_position_change(
    session: AsyncSession, scope: AccessScope, user: User, changes: Mapping[str, Any]
) -> None:
    new_role = changes["role"]
    new_department_id = changes.get("department_id")
    if user.id == scope.user_id:
        raise EditNotAllowed("You cannot change your own role or position")
    if new_role is not user.role and not can_manage_organization(scope):
        raise EditNotAllowed("Only the Org Manager can change roles")
    await check_position_rights(session, scope, new_role, changes.get("team_id"), new_department_id)
    stays_supervisor_here = new_role is Role.SUPERVISOR and new_department_id == user.department_id
    if user.role is Role.SUPERVISOR and not stays_supervisor_here:
        await check_has_no_teams(session, scope, user)


async def check_deactivation(session: AsyncSession, scope: AccessScope, user: User) -> None:
    if user.id == scope.user_id:
        raise EditNotAllowed("You cannot deactivate yourself")
    if user.role is Role.SUPERVISOR:
        await check_has_no_teams(session, scope, user)


async def check_has_no_teams(session: AsyncSession, scope: AccessScope, supervisor: User) -> None:
    # The user manages this supervisor's department, so all of the supervisor's teams are in scope.
    team_names = await list_supervised_team_names(session, scope, supervisor.id)
    if team_names:
        raise EditConflict(
            f"{supervisor.full_name} still supervises {', '.join(team_names)};"
            " give those teams another supervisor first"
        )
