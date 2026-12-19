from redis import Redis
from sqlalchemy.orm import Session

from app import login_attempts, refresh_tokens, users
from app.config import Settings
from app.passwords import hash_password, needs_rehash, verify_password
from app.schemas import LoginRequest, Tokens


class LoginFailed(Exception):
    pass


class LoginLocked(Exception):
    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__(f"logins refused for {retry_after_seconds} seconds")
        self.retry_after_seconds = retry_after_seconds


def log_in(session: Session, redis: Redis, settings: Settings, request: LoginRequest) -> Tokens:
    # A locked email is refused before its password is checked, so guessing costs no Argon2
    # work and a right guess during the lockout is not confirmed.
    locked_seconds = login_attempts.seconds_locked(redis, settings, request.email)
    if locked_seconds:
        raise LoginLocked(locked_seconds)
    user = users.find_user_by_email(session, request.email)
    if user is None or not verify_password(user.password_hash, request.password):
        login_attempts.record_failure(redis, settings, request.email)
        raise LoginFailed(request.email)
    login_attempts.clear(redis, request.email)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(request.password)
        session.commit()
    return refresh_tokens.issue_tokens(redis, settings, user.id)
