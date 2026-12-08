import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Department, Organization, Role, Team, User

pytestmark = pytest.mark.anyio


async def add_department(session: AsyncSession) -> Department:
    organization = Organization(name="Example")
    session.add(organization)
    await session.flush()
    department = Department(organization_id=organization.id, name="Engineering")
    session.add(department)
    await session.flush()
    return department


async def add_team(session: AsyncSession) -> Team:
    department = await add_department(session)
    supervisor = User(
        email="supervisor@example.test",
        full_name="Supervisor",
        role=Role.SUPERVISOR,
        department_id=department.id,
    )
    session.add(supervisor)
    await session.flush()
    team = Team(department_id=department.id, name="Platform", supervisor_id=supervisor.id)
    session.add(team)
    await session.flush()
    return team


async def test_member_without_team_is_rejected(session: AsyncSession) -> None:
    session.add(User(email="member@example.test", full_name="Member", role=Role.MEMBER))

    with pytest.raises(IntegrityError, match="ck_users_position_matches_role"):
        await session.flush()


async def test_supervisor_without_department_is_rejected(session: AsyncSession) -> None:
    session.add(User(email="other@example.test", full_name="Other", role=Role.SUPERVISOR))

    with pytest.raises(IntegrityError, match="ck_users_position_matches_role"):
        await session.flush()


async def test_supervisor_cannot_be_placed_in_a_team(session: AsyncSession) -> None:
    team = await add_team(session)
    session.add(
        User(
            email="other@example.test",
            full_name="Other",
            role=Role.SUPERVISOR,
            team_id=team.id,
            department_id=team.department_id,
        )
    )

    with pytest.raises(IntegrityError, match="ck_users_position_matches_role"):
        await session.flush()


async def test_second_active_head_for_a_department_is_rejected(session: AsyncSession) -> None:
    department = await add_department(session)
    for name in ("first", "second"):
        session.add(
            User(
                email=f"{name}@example.test",
                full_name=name.title(),
                role=Role.DEPARTMENT_HEAD,
                department_id=department.id,
            )
        )

    with pytest.raises(IntegrityError, match="uq_users_active_department_head"):
        await session.flush()


async def test_department_gets_a_new_head_once_the_old_one_is_inactive(
    session: AsyncSession,
) -> None:
    department = await add_department(session)
    for name, is_active in (("old", False), ("new", True)):
        session.add(
            User(
                email=f"{name}@example.test",
                full_name=name.title(),
                role=Role.DEPARTMENT_HEAD,
                department_id=department.id,
                is_active=is_active,
            )
        )
    await session.flush()

    heads = await session.scalars(select(User.email).where(User.department_id == department.id))
    assert sorted(heads) == ["new@example.test", "old@example.test"]


async def test_team_without_supervisor_is_rejected(session: AsyncSession) -> None:
    department = await add_department(session)
    session.add(Team(department_id=department.id, name="Platform"))

    with pytest.raises(IntegrityError, match="supervisor_id"):
        await session.flush()


async def test_team_cannot_have_a_supervisor_from_another_department(
    session: AsyncSession,
) -> None:
    team = await add_team(session)
    other_department = await add_department(session)
    session.add(
        Team(department_id=other_department.id, name="Payments", supervisor_id=team.supervisor_id)
    )

    with pytest.raises(IntegrityError, match="fk_teams_supervisor_id_users"):
        await session.flush()


async def test_supervisor_cannot_leave_the_department_of_their_team(
    session: AsyncSession,
) -> None:
    team = await add_team(session)
    other_department = await add_department(session)
    supervisor = await session.get_one(User, team.supervisor_id)
    supervisor.department_id = other_department.id

    with pytest.raises(IntegrityError, match="fk_teams_supervisor_id_users"):
        await session.flush()


async def test_email_with_capital_letters_is_rejected(session: AsyncSession) -> None:
    session.add(User(email="Manager@example.test", full_name="Manager", role=Role.ORG_MANAGER))

    with pytest.raises(IntegrityError, match="ck_users_email_lowercase"):
        await session.flush()
