import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.passwords import hash_password, verify_password
from app.db.models import User
from scripts.set_demo_passwords import set_demo_passwords

pytestmark = pytest.mark.anyio


def has_password(user: User, password: str) -> bool:
    return user.password_hash is not None and verify_password(user.password_hash, password)


async def test_users_without_a_password_get_the_demo_password_and_others_keep_theirs(
    session: AsyncSession, demo_users: dict[str, User]
) -> None:
    rohan = demo_users["Rohan"]
    rohan.password_hash = hash_password("own password")

    updated_count = await set_demo_passwords(session, "demo password")

    others = [user for user in demo_users.values() if user is not rohan]
    assert updated_count == len(others)
    assert has_password(rohan, "own password")
    assert all(has_password(user, "demo password") for user in others)
    assert len({user.password_hash for user in others}) == len(others)
