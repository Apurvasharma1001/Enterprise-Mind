from collections.abc import Sequence

from sqlalchemy import ColumnElement, and_, or_, select, true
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


async def get_department(
    session: AsyncSession, scope: AccessScope, department_id: int
) -> Department | None:
    """Return the department, or None when it is outside the scope or does not exist."""
    require_scope(scope)
    query = select(Department).where(
        Department.id == department_id, Department.id.in_(scope.department_ids)
    )
    return await session.scalar(query)


async def get_team(session: AsyncSession, scope: AccessScope, team_id: int) -> Team | None:
    """Return the team, or None when it is outside the scope or does not exist."""
    require_scope(scope)
    query = select(Team).where(Team.id == team_id, Team.id.in_(scope.team_ids))
    return await session.scalar(query)


async def get_user(session: AsyncSession, scope: AccessScope, user_id: int) -> User | None:
    """Return the person, or None when list_users would not show them."""
    require_scope(scope)
    return await session.scalar(select(User).where(User.id == user_id, visible_users(scope)))


async def list_supervised_team_names(
    session: AsyncSession, scope: AccessScope, supervisor_id: int
) -> list[str]:
    require_scope(scope)
    query = (
        select(Team.name)
        .where(Team.supervisor_id == supervisor_id, Team.id.in_(scope.team_ids))
        .order_by(Team.name)
    )
    return list(await session.scalars(query))


def visible_users(scope: AccessScope) -> ColumnElement[bool]:
    if scope.role is Role.ORG_MANAGER:
        return true()
    if scope.role is Role.DEPARTMENT_HEAD:
        # Everyone in the department, including supervisors who have no team yet.
        return or_(
            User.role == Role.ORG_MANAGER,
            User.department_id.in_(scope.department_ids),
            User.team_id.in_(scope.team_ids),
        )
    # Members and supervisors see the people of their teams, those teams' supervisors and the
    # managers above them, but not the department's other supervisors.
    supervisors_of_visible_teams = select(Team.supervisor_id).where(Team.id.in_(scope.team_ids))
    return or_(
        User.id == scope.user_id,
        User.role == Role.ORG_MANAGER,
        User.team_id.in_(scope.team_ids),
        User.id.in_(supervisors_of_visible_teams),
        and_(User.role == Role.DEPARTMENT_HEAD, User.department_id.in_(scope.department_ids)),
    )
