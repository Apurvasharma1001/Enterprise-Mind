from typing import Self

from fastapi import APIRouter, status
from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from app.api.dependencies import DatabaseSession
from app.api.field_types import Email, GitHubUsername, Name
from app.auth.dependencies import CurrentScope, CurrentUser
from app.db.models import Role
from app.db.repositories import user_edits
from app.db.repositories.hierarchy import list_users

router = APIRouter(tags=["users"])


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: Role
    team_id: int | None
    department_id: int | None
    github_username: str | None
    is_active: bool


class ScopeResponse(BaseModel):
    team_ids: list[int]
    department_ids: list[int]


class MeResponse(BaseModel):
    user: UserResponse
    scope: ScopeResponse


class UserCreate(BaseModel):
    email: Email
    full_name: Name
    github_username: GitHubUsername | None = None
    role: Role
    team_id: int | None = None
    department_id: int | None = None

    @model_validator(mode="after")
    def check_position(self) -> Self:
        check_position_fits_role(self.role, self.team_id, self.department_id)
        return self


class UserUpdate(BaseModel):
    email: Email | None = None
    full_name: Name | None = None
    github_username: GitHubUsername | None = None
    is_active: bool | None = None
    role: Role | None = None
    team_id: int | None = None
    department_id: int | None = None

    @field_validator("email", "full_name", "is_active", "role", mode="before")
    @classmethod
    def reject_null(cls, value: object) -> object:
        # A field left out keeps its value; null is not a value these fields can take.
        # github_username may be null, which removes it.
        if value is None:
            raise ValueError("cannot be null")
        return value

    @model_validator(mode="after")
    def check_position(self) -> Self:
        if self.role is not None:
            check_position_fits_role(self.role, self.team_id, self.department_id)
        elif {"team_id", "department_id"} & self.model_fields_set:
            # A position is changed as a whole, so a move names the role it keeps.
            raise ValueError("give the role together with team_id or department_id")
        return self


def check_position_fits_role(role: Role, team_id: int | None, department_id: int | None) -> None:
    # The same rule as the users table's CHECK, so a bad request gets a 422 before any query.
    match role:
        case Role.ORG_MANAGER:
            raise ValueError("there is one Org Manager; no other user can have that role")
        case Role.MEMBER:
            if team_id is None or department_id is not None:
                raise ValueError("a member needs a team_id and no department_id")
        case Role.DEPARTMENT_HEAD | Role.SUPERVISOR:
            if department_id is None or team_id is not None:
                raise ValueError(f"a {role.value} needs a department_id and no team_id")


@router.get("/me")
async def read_me(user: CurrentUser, scope: CurrentScope) -> MeResponse:
    return MeResponse(
        user=UserResponse.model_validate(user),
        scope=ScopeResponse(
            team_ids=sorted(scope.team_ids), department_ids=sorted(scope.department_ids)
        ),
    )


@router.get("/users")
async def read_users(session: DatabaseSession, scope: CurrentScope) -> list[UserResponse]:
    users = await list_users(session, scope)
    return [UserResponse.model_validate(user) for user in users]


@router.post("/users", status_code=status.HTTP_201_CREATED)
async def create_user(
    user_create: UserCreate, session: DatabaseSession, scope: CurrentScope
) -> UserResponse:
    user = await user_edits.create_user(session, scope, **user_create.model_dump())
    await session.commit()
    return UserResponse.model_validate(user)


@router.patch("/users/{user_id}")
async def update_user(
    user_id: int, user_update: UserUpdate, session: DatabaseSession, scope: CurrentScope
) -> UserResponse:
    changes = user_update.model_dump(exclude_unset=True)
    user = await user_edits.update_user(session, scope, user_id, changes)
    await session.commit()
    return UserResponse.model_validate(user)
