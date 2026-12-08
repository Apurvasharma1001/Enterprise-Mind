from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import CurrentScope, CurrentUser
from app.db.models import Role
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
