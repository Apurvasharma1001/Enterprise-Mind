from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.dependencies import AppSettings, DatabaseSession
from app.auth.access_scope import AccessScope, resolve_access_scope
from app.auth.tokens import InvalidToken, read_access_token
from app.db.models import User

# Answers 401 with "WWW-Authenticate: Bearer" itself when the Authorization header is missing.
bearer_scheme = HTTPBearer()


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer_scheme)],
    session: DatabaseSession,
    settings: AppSettings,
) -> User:
    """Return the active user named by the bearer token, or answer 401."""
    secret_key = settings.jwt_secret_key.get_secret_value()
    try:
        user_id = read_access_token(credentials.credentials, secret_key)
    except InvalidToken:
        raise not_authenticated() from None
    user = await session.get(User, user_id)
    # Checked on every request, so a deactivated user loses access at once, not when the token
    # expires.
    if user is None or not user.is_active:
        raise not_authenticated()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_access_scope(session: DatabaseSession, user: CurrentUser) -> AccessScope:
    """Resolve the signed-in user's access scope for this request."""
    return await resolve_access_scope(session, user)


CurrentScope = Annotated[AccessScope, Depends(get_access_scope)]


def not_authenticated() -> HTTPException:
    """Build the 401 reply for a token that is invalid, expired or names no active user."""
    # The same reply HTTPBearer gives for a missing token, so a bad token reveals nothing more.
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )
