from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis import Redis
from sqlalchemy.orm import Session

from app import login, refresh_tokens, users
from app.config import Settings, get_settings
from app.database import get_engine, get_session
from app.models import Base
from app.redis_client import get_redis
from app.schemas import LoginRequest, RefreshRequest, SignUpRequest, Tokens, UserRead
from app.tokens import InvalidAccessToken, read_user_id


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # The service has one table, so it creates it at startup instead of running migrations.
    Base.metadata.create_all(get_engine())
    yield


app = FastAPI(title="Auth Service", lifespan=lifespan)

SessionDependency = Annotated[Session, Depends(get_session)]
RedisDependency = Annotated[Redis, Depends(get_redis)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]
BearerDependency = Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/users", status_code=status.HTTP_201_CREATED)
def sign_up(request: SignUpRequest, session: SessionDependency) -> UserRead:
    try:
        user = users.create_user(session, request)
    except users.EmailTaken:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already signed up") from None
    return UserRead(id=user.id, email=user.email)


@app.get("/users/me")
def read_current_user(
    credentials: BearerDependency, session: SessionDependency, settings: SettingsDependency
) -> UserRead:
    try:
        user_id = read_user_id(credentials.credentials, settings)
    except InvalidAccessToken:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid access token") from None
    user = users.get_user(session, user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid access token")
    return UserRead(id=user.id, email=user.email)


@app.post("/login")
def log_in(
    request: LoginRequest,
    session: SessionDependency,
    redis: RedisDependency,
    settings: SettingsDependency,
) -> Tokens:
    try:
        return login.log_in(session, redis, settings, request)
    except login.LoginLocked as error:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many failed logins",
            headers={"Retry-After": str(error.retry_after_seconds)},
        ) from None
    except login.LoginFailed:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password") from None


@app.post("/token/refresh")
def refresh(
    request: RefreshRequest, redis: RedisDependency, settings: SettingsDependency
) -> Tokens:
    try:
        return refresh_tokens.rotate(redis, settings, request.refresh_token)
    except refresh_tokens.RefreshTokenUnknown:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown refresh token") from None


@app.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def log_out(request: RefreshRequest, redis: RedisDependency) -> None:
    refresh_tokens.revoke(redis, request.refresh_token)
