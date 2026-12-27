from typing import Annotated

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, StringConstraints
from redis.asyncio import Redis

from app.api.dependencies import AppSettings, DatabaseSession, RedisClient
from app.auth.login import authenticate
from app.auth.refresh_tokens import (
    issue_refresh_token,
    redeem_refresh_token,
    revoke_refresh_token,
)
from app.auth.tokens import ACCESS_TOKEN_LIFETIME, create_access_token
from app.config import Settings
from app.db.models import User

router = APIRouter(prefix="/auth", tags=["auth"])

# One reply for every kind of failure, so a caller cannot tell which emails have accounts.
LOGIN_FAILED = "Email or password is incorrect"
REFRESH_FAILED = "Refresh token is invalid or expired"


class LoginRequest(BaseModel):
    # Emails are stored in lower case, so the one typed at sign-in is lowered to match.
    email: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True)]
    password: str


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    # Seconds until the access token expires, so the client knows when to refresh it.
    expires_in: int


@router.post("/login")
async def login(
    login_request: LoginRequest,
    session: DatabaseSession,
    redis: RedisClient,
    settings: AppSettings,
) -> TokenPair:
    user = await authenticate(session, login_request.email, login_request.password)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=LOGIN_FAILED)
    return await issue_token_pair(redis, user.id, settings)


@router.post("/refresh")
async def refresh(
    refresh_request: RefreshTokenRequest,
    session: DatabaseSession,
    redis: RedisClient,
    settings: AppSettings,
) -> TokenPair:
    # The reply brings a new refresh token, and the old one runs out soon after its use.
    user_id = await redeem_refresh_token(redis, refresh_request.refresh_token)
    user = None if user_id is None else await session.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=REFRESH_FAILED)
    return await issue_token_pair(redis, user.id, settings)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(logout_request: RefreshTokenRequest, redis: RedisClient) -> None:
    await revoke_refresh_token(redis, logout_request.refresh_token)


async def issue_token_pair(redis: Redis, user_id: int, settings: Settings) -> TokenPair:
    return TokenPair(
        access_token=create_access_token(user_id, settings.jwt_secret_key.get_secret_value()),
        refresh_token=await issue_refresh_token(redis, user_id),
        expires_in=int(ACCESS_TOKEN_LIFETIME.total_seconds()),
    )
