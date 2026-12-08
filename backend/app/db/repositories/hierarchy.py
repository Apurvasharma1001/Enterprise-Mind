from collections.abc import Sequence

from sqlalchemy import ColumnElement, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import AccessScope, require_scope
from app.db.models import Department, Role, Team, User


async def list_departments(session: AsyncSession, scope: AccessScope) -> Sequence[Department]:
    require_scope(scope)
    query = (
        select(Department).where(Department.id.in_(scope.department_ids)).order_by(Department.name)
    )
    return (await session.scalars(query)).all()


async def list_teams(session: AsyncSession, scope: AccessScope) -> Sequence[Team]:
    require_scope(scope)
    query = select(Team).where(Team.id.in_(scope.team_ids)).order_by(Team.name)
    return (await session.scalars(query)).all()


async def list_users(session: AsyncSession, scope: AccessScope) -> Sequence[User]:
    """List the user, the people in their scope and the managers above them."""
    require_scope(scope)
    query = select(User).where(visible_users(scope)).order_by(User.full_name)
    return (await session.scalars(query)).all()


def visible_users(scope: AccessScope) -> ColumnElement[bool]:
    if scope.role is Role.ORG_MANAGER:
        # The Org Manager's scope is the whole organization. That includes a supervisor who has no
        # team yet, whom the conditions below would miss.
        return true()
    supervisors_of_visible_teams = select(Team.supervisor_id).where(Team.id.in_(scope.team_ids))
    return or_(
        User.id == scope.user_id,
        User.role == Role.ORG_MANAGER,
        User.team_id.in_(scope.team_ids),
        User.id.in_(supervisors_of_visible_teams),
        # Department heads are the only users with a department_id.
        User.department_id.in_(scope.department_ids),
    )
