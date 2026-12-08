"""Give every user who has no password the shared demo password from DEMO_USER_PASSWORD in .env.

Run from the backend folder: uv run python -m scripts.set_demo_passwords
"""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.passwords import hash_password
from app.config import Settings
from app.db.models import User
from app.db.session import create_database_engine, create_session_factory


async def set_demo_passwords(session: AsyncSession, demo_password: str) -> int:
    """Set the demo password for each user who has none, and return how many were set."""
    users = (await session.scalars(select(User).where(User.password_hash.is_(None)))).all()
    for user in users:
        # A new salt for each user, so the stored hashes differ although the password is shared.
        user.password_hash = hash_password(demo_password)
    await session.flush()
    return len(users)


async def apply_demo_password(settings: Settings, demo_password: str) -> int:
    engine = create_database_engine(settings)
    try:
        async with create_session_factory(engine).begin() as session:
            return await set_demo_passwords(session, demo_password)
    finally:
        await engine.dispose()


def main() -> None:
    settings = Settings()
    if settings.demo_user_password is None:
        raise SystemExit("Passwords not set: DEMO_USER_PASSWORD is missing from .env")
    demo_password = settings.demo_user_password.get_secret_value()
    user_count = asyncio.run(apply_demo_password(settings, demo_password))
    print(f"Set the demo password for {user_count} users who had none.")


if __name__ == "__main__":
    main()
