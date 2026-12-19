from sqlalchemy.orm import Session

from app import users
from app.config import Settings
from app.passwords import verify_password
from app.schemas import AccessToken, LoginRequest
from app.tokens import create_access_token


class LoginFailed(Exception):
    pass


def log_in(session: Session, settings: Settings, request: LoginRequest) -> AccessToken:
    user = users.find_user_by_email(session, request.email)
    if user is None or not verify_password(user.password_hash, request.password):
        raise LoginFailed(request.email)
    return AccessToken(access_token=create_access_token(user.id, settings))
