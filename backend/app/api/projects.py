from fastapi import APIRouter, status
from pydantic import BaseModel, ConfigDict, field_validator

from app.api.dependencies import DatabaseSession
from app.api.field_types import Description, Name, Percentage
from app.api.users import UserResponse
from app.auth.dependencies import CurrentScope
from app.db.models import ProjectStatus
from app.db.repositories import project_edits
from app.db.repositories.projects import list_project_members, list_projects

router = APIRouter(tags=["projects"])


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    team_id: int
    name: str
    description: str | None
    declared_status: ProjectStatus
    declared_progress: int | None
    created_by: int


class ProjectCreate(BaseModel):
    team_id: int
    name: Name
    description: Description | None = None
    declared_status: ProjectStatus = ProjectStatus.PLANNED
    declared_progress: Percentage | None = None


class ProjectUpdate(BaseModel):
    name: Name | None = None
    description: Description | None = None
    declared_status: ProjectStatus | None = None
    declared_progress: Percentage | None = None

    @field_validator("name", "declared_status", mode="before")
    @classmethod
    def reject_null(cls, value: object) -> object:
        # A field left out keeps its value; null is not a value these fields can take.
        # description and declared_progress may be null, which clears them.
        if value is None:
            raise ValueError("cannot be null")
        return value


class ProjectMemberRequest(BaseModel):
    user_id: int


@router.get("/projects")
async def read_projects(session: DatabaseSession, scope: CurrentScope) -> list[ProjectResponse]:
    projects = await list_projects(session, scope)
    return [ProjectResponse.model_validate(project) for project in projects]


@router.post("/projects", status_code=status.HTTP_201_CREATED)
async def create_project(
    project_create: ProjectCreate, session: DatabaseSession, scope: CurrentScope
) -> ProjectResponse:
    project = await project_edits.create_project(session, scope, **project_create.model_dump())
    await session.commit()
    return ProjectResponse.model_validate(project)


@router.get("/projects/{project_id}")
async def read_project(
    project_id: int, session: DatabaseSession, scope: CurrentScope
) -> ProjectResponse:
    project = await project_edits.find_project(session, scope, project_id)
    return ProjectResponse.model_validate(project)


@router.patch("/projects/{project_id}")
async def update_project(
    project_id: int, project_update: ProjectUpdate, session: DatabaseSession, scope: CurrentScope
) -> ProjectResponse:
    changes = project_update.model_dump(exclude_unset=True)
    project = await project_edits.update_project(session, scope, project_id, changes)
    await session.commit()
    return ProjectResponse.model_validate(project)


@router.get("/projects/{project_id}/members")
async def read_project_members(
    project_id: int, session: DatabaseSession, scope: CurrentScope
) -> list[UserResponse]:
    # A project outside the scope gets 404, not an empty list that would confirm it exists.
    await project_edits.find_project(session, scope, project_id)
    members = await list_project_members(session, scope, project_id)
    return [UserResponse.model_validate(member) for member in members]


@router.post("/projects/{project_id}/members", status_code=status.HTTP_201_CREATED)
async def add_project_member(
    project_id: int,
    member_request: ProjectMemberRequest,
    session: DatabaseSession,
    scope: CurrentScope,
) -> UserResponse:
    user = await project_edits.add_project_member(
        session, scope, project_id, member_request.user_id
    )
    await session.commit()
    return UserResponse.model_validate(user)


@router.delete("/projects/{project_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_project_member(
    project_id: int, user_id: int, session: DatabaseSession, scope: CurrentScope
) -> None:
    await project_edits.remove_project_member(session, scope, project_id, user_id)
    await session.commit()
