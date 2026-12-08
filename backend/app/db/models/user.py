from enum import StrEnum

from sqlalchemy import CheckConstraint, Enum, ForeignKey, Identity, String, Text, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import NAME_MAX_LENGTH, Base

# The longest address SMTP accepts (RFC 5321).
EMAIL_MAX_LENGTH = 254
GITHUB_USERNAME_MAX_LENGTH = 39

# A member sits in a team and a department head in a department. Supervisors (whose teams are
# found through teams.supervisor_id) and the Org Manager (who covers everything) have neither.
POSITION_MATCHES_ROLE = (
    "(role = 'member' AND team_id IS NOT NULL AND department_id IS NULL)"
    " OR (role = 'department_head' AND department_id IS NOT NULL AND team_id IS NULL)"
    " OR (role IN ('org_manager', 'supervisor') AND team_id IS NULL AND department_id IS NULL)"
)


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
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    email: Mapped[str] = mapped_column(String(EMAIL_MAX_LENGTH), unique=True)
    password_hash: Mapped[str | None] = mapped_column(Text)
    full_name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH))
    # Text with a CHECK instead of a PostgreSQL enum type, which is hard to change in a migration.
    role: Mapped[Role] = mapped_column(
        Enum(
            Role,
            name="role",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda roles: [role.value for role in roles],
        )
    )
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"))
    # Only department heads have a department_id, so a unique one means one head per department.
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), unique=True)
    github_username: Mapped[str | None] = mapped_column(
        String(GITHUB_USERNAME_MAX_LENGTH), unique=True
    )
    is_active: Mapped[bool] = mapped_column(server_default=true())
