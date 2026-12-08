from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Role, Team, User, UserCommitIdentity
from scripts.seed_hierarchy import DatabaseNotEmpty, insert_hierarchy, read_hierarchy

pytestmark = pytest.mark.anyio

DEMO_SEED_FILE = Path(__file__).resolve().parents[3] / "data" / "seed" / "hierarchy.toml"


async def test_demo_seed_loads_every_role(session: AsyncSession) -> None:
    await insert_hierarchy(session, read_hierarchy(DEMO_SEED_FILE))

    roles = Counter((await session.scalars(select(User.role))).all())
    assert roles == {
        Role.ORG_MANAGER: 1,
        Role.DEPARTMENT_HEAD: 2,
        Role.SUPERVISOR: 3,
        Role.MEMBER: 6,
    }
    assert await session.scalar(select(func.count()).select_from(Team)) == 4


async def test_supervisor_of_two_teams_is_linked_to_both(session: AsyncSession) -> None:
    await insert_hierarchy(session, read_hierarchy(DEMO_SEED_FILE))

    supervisor_id = await session.scalar(
        select(User.id).where(User.email == "kavya.iyer@technova.test")
    )
    team_names = await session.scalars(select(Team.name).where(Team.supervisor_id == supervisor_id))
    assert sorted(team_names) == ["Payments", "Platform"]


async def test_seed_links_each_commit_email_to_its_person(session: AsyncSession) -> None:
    await insert_hierarchy(session, read_hierarchy(DEMO_SEED_FILE))

    rows = await session.execute(
        select(User.email, UserCommitIdentity.email).join(
            UserCommitIdentity, UserCommitIdentity.user_id == User.id
        )
    )
    # Each demo person lists one commit email: their work address, which is also their sign-in.
    pairs = rows.all()
    assert len(pairs) == 12
    assert all(sign_in_email == commit_email for sign_in_email, commit_email in pairs)


async def test_seed_refuses_a_database_that_has_an_organization(session: AsyncSession) -> None:
    hierarchy = read_hierarchy(DEMO_SEED_FILE)
    await insert_hierarchy(session, hierarchy)

    with pytest.raises(DatabaseNotEmpty):
        await insert_hierarchy(session, hierarchy)
