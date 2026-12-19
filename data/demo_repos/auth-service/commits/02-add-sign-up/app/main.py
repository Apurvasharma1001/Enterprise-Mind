from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy.orm import Session

from app import users
from app.database import get_engine, get_session
from app.models import Base
from app.schemas import SignUpRequest, UserRead


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # The service has one table, so it creates it at startup instead of running migrations.
    Base.metadata.create_all(get_engine())
    yield


app = FastAPI(title="Auth Service", lifespan=lifespan)

SessionDependency = Annotated[Session, Depends(get_session)]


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
