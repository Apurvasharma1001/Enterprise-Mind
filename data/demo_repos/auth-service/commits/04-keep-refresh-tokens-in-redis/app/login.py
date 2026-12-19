from redis import Redis
from sqlalchemy.orm import Session

from app import refresh_tokens, users
from app.config import Settings
from app.passwords import verify_password
from app.schemas import LoginRequest, Tokens


class LoginFailed(Exception):
    pass


def log_in(session: Session, redis: Redis, settings: Settings, request: LoginRequest) -> Tokens:
    user = users.find_user_by_email(session, request.email)
    if user is None or not verify_password(user.password_hash, request.password):
        raise LoginFailed(request.email)
    return refresh_tokens.issue_tokens(redis, settings, user.id)
