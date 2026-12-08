import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.passwords import hash_password, verify_password
from app.db.models import User

# Checked when the email is unknown or has no password, so every failed sign-in costs one hash
# check and the reply time does not reveal which emails have accounts.
UNKNOWN_USER_PASSWORD_HASH = hash_password("no account has this password")


async def authenticate(session: AsyncSession, email: str, password: str) -> User | None:
    """Return the active user with this email (lower case, as stored) and password, or None."""
    # Signing in happens before the user has an access scope, so this lookup is not scoped.
    user = await session.scalar(select(User).where(User.email == email))
    # A hash check takes tens of milliseconds of CPU, so it runs in a thread and the server keeps
    # answering other requests meanwhile.
    if user is None or user.password_hash is None:
        await asyncio.to_thread(verify_password, UNKNOWN_USER_PASSWORD_HASH, password)
        return None
    password_matches = await asyncio.to_thread(verify_password, user.password_hash, password)
    if not password_matches or not user.is_active:
        return None
    return user
