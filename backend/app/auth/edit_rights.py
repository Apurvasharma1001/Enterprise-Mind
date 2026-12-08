from typing import assert_never

from app.auth.access_scope import AccessScope
from app.db.models import Role


def can_manage_organization(scope: AccessScope) -> bool:
    """Departments, department heads and roles belong to the Org Manager alone (FR-54)."""
    return scope.role is Role.ORG_MANAGER


def can_manage_department(scope: AccessScope, department_id: int) -> bool:
    """A department's teams and supervisors belong to the Org Manager and the department head."""
    return (
        scope.role in (Role.ORG_MANAGER, Role.DEPARTMENT_HEAD)
        and department_id in scope.department_ids
    )


def can_manage_members(scope: AccessScope, team_id: int) -> bool:
    """A team's members belong to the Org Manager, the department head and the team's supervisor."""
    # Each of those roles has in scope exactly the teams whose members they manage (FR-50).
    return scope.role is not Role.MEMBER and team_id in scope.team_ids


def can_edit_project(scope: AccessScope, team_id: int, is_project_member: bool) -> bool:
    """A member edits the projects they belong to; managers every project of a team in scope."""
    # FR-09 lets a project's members and its managers change it; FR-54 keeps everyone else out.
    if team_id not in scope.team_ids:
        return False
    return scope.role is not Role.MEMBER or is_project_member


def can_manage_position(
    scope: AccessScope, role: Role, team_id: int | None, department_id: int | None
) -> bool:
    """Return whether the user may add, change or move someone in this role and position."""
    match role:
        case Role.MEMBER:
            return team_id is not None and can_manage_members(scope, team_id)
        case Role.SUPERVISOR:
            return department_id is not None and can_manage_department(scope, department_id)
        case Role.DEPARTMENT_HEAD | Role.ORG_MANAGER:
            return can_manage_organization(scope)
        case _:
            assert_never(role)
