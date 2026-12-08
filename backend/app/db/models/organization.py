from sqlalchemy import ForeignKey, ForeignKeyConstraint, Identity, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import NAME_MAX_LENGTH, Base


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH))


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("organization_id", "name"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH))


class Team(Base):
    __tablename__ = "teams"
    __table_args__ = (
        UniqueConstraint("department_id", "name"),
        # The supervisor is found by user id and department id together, so the database refuses
        # a supervisor from another department. users.team_id points at teams and this points at
        # users, so one of the two keys has to be added after both tables exist; use_alter marks
        # this one.
        ForeignKeyConstraint(
            ["supervisor_id", "department_id"],
            ["users.id", "users.department_id"],
            use_alter=True,
        ),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH))
    supervisor_id: Mapped[int]
