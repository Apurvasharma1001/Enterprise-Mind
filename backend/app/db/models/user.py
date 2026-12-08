from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import NAME_MAX_LENGTH, Base, build_text_enum

# The longest address SMTP accepts (RFC 5321).
EMAIL_MAX_LENGTH = 254
GITHUB_USERNAME_MAX_LENGTH = 39

# A member sits in a team. A department head and a supervisor belong to a department; a
# supervisor's teams are found through teams.supervisor_id. The Org Manager has neither.
POSITION_MATCHES_ROLE = (
    "(role = 'member' AND team_id IS NOT NULL AND department_id IS NULL)"
    " OR (role IN ('department_head', 'supervisor') AND department_id IS NOT NULL"
    " AND team_id IS NULL)"
    " OR (role = 'org_manager' AND team_id IS NULL AND department_id IS NULL)"
)
# A deactivated head keeps their department_id, so only active heads count when the department
# gets a new head.
ACTIVE_DEPARTMENT_HEAD = "role = 'department_head' AND is_active"


class Role(StrEnum):
    ORG_MANAGER = "org_manager"
    DEPARTMENT_HEAD = "department_head"
    SUPERVISOR = "supervisor"
    MEMBER = "member"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(POSITION_MATCHES_ROLE, name="position_matches_role"),
        # Email addresses and GitHub usernames ignore case. Storing them in lower case lets the
        # unique constraints catch duplicates such as "Asha" and "asha".
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        CheckConstraint(
            "github_username = lower(github_username)", name="github_username_lowercase"
        ),
        Index(
            "uq_users_active_department_head",
            "department_id",
            unique=True,
            postgresql_where=text(ACTIVE_DEPARTMENT_HEAD),
        ),
        # Teams refer to their supervisor by this pair (see Team), which needs it to be unique.
        UniqueConstraint("id", "department_id"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    email: Mapped[str] = mapped_column(String(EMAIL_MAX_LENGTH), unique=True)
    password_hash: Mapped[str | None] = mapped_column(Text)
    full_name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH))
    role: Mapped[Role] = mapped_column(build_text_enum(Role, "role"))
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"))
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    github_username: Mapped[str | None] = mapped_column(
        String(GITHUB_USERNAME_MAX_LENGTH), unique=True
    )
    is_active: Mapped[bool] = mapped_column(server_default=true())


class UserCommitIdentity(Base):
    """An email address that a user writes commits with, registered on their profile (FR-08)."""

    __tablename__ = "user_commit_identities"
    __table_args__ = (CheckConstraint("email = lower(email)", name="email_lowercase"),)

    # The address is the key, so it belongs to one user and a commit never matches two people.
    email: Mapped[str] = mapped_column(String(EMAIL_MAX_LENGTH), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
