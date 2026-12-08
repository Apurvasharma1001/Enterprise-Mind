from dataclasses import dataclass
from typing import assert_never

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Department, Role, Team, User


class ScopeRequired(Exception):
    """A read of scoped data was called without an AccessScope."""


@dataclass(frozen=True)
class AccessScope:
    """The teams and departments a user may see, worked out from their place in the hierarchy."""

    user_id: int
    role: Role
    team_ids: frozenset[int]
    department_ids: frozenset[int]


def require_scope(scope: AccessScope) -> None:
    """Raise ScopeRequired unless an AccessScope was passed; every scoped read calls this first."""
    # The type hints catch a missing scope before the code runs. This check also catches it at
    # run time, for example a None that arrived through untyped code.
    if not isinstance(scope, AccessScope):
        raise ScopeRequired("this read needs the user's access scope")


async def resolve_access_scope(session: AsyncSession, user: User) -> AccessScope:
    """Work out the user's scope from their current position in the hierarchy (FR-50)."""
    match user.role:
        case Role.ORG_MANAGER:
            team_query = select(Team.id)
            department_query = select(Department.id)
        case Role.DEPARTMENT_HEAD:
            team_query = select(Team.id).where(Team.department_id == user.department_id)
            department_query = select(Department.id).where(Department.id == user.department_id)
        case Role.SUPERVISOR:
            team_query = select(Team.id).where(Team.supervisor_id == user.id)
            department_query = select(Department.id).where(Department.id == user.department_id)
        case Role.MEMBER:
            team_query = select(Team.id).where(Team.id == user.team_id)
            department_query = select(Team.department_id).where(Team.id == user.team_id)
        case _:
            # mypy reports this line if a new role is added without a scope rule.
            assert_never(user.role)
    return AccessScope(
        user_id=user.id,
        role=user.role,
        team_ids=frozenset(await session.scalars(team_query)),
        department_ids=frozenset(await session.scalars(department_query)),
    )
