from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import User
from app.passwords import hash_password
from app.schemas import SignUpRequest


class EmailTaken(Exception):
    pass


def create_user(session: Session, request: SignUpRequest) -> User:
    user = User(email=request.email, password_hash=hash_password(request.password))
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise EmailTaken(request.email) from None
    return user


def find_user_by_email(session: Session, email: str) -> User | None:
    return session.scalars(select(User).where(User.email == email)).first()


def get_user(session: Session, user_id: int) -> User | None:
    return session.get(User, user_id)
