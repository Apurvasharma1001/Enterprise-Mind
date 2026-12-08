from fastapi import APIRouter, status
from pydantic import BaseModel, ConfigDict, field_validator

from app.api.dependencies import DatabaseSession
from app.api.field_types import Name
from app.auth.dependencies import CurrentScope
from app.db.repositories import hierarchy_edits
from app.db.repositories.hierarchy import list_departments, list_teams

router = APIRouter(tags=["hierarchy"])


class DepartmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class TeamResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    department_id: int
    supervisor_id: int


class DepartmentRequest(BaseModel):
    name: Name


class TeamCreate(BaseModel):
    department_id: int
    name: Name
    supervisor_id: int


class TeamUpdate(BaseModel):
    name: Name | None = None
    supervisor_id: int | None = None

    @field_validator("name", "supervisor_id", mode="before")
    @classmethod
    def reject_null(cls, value: object) -> object:
        # A field left out keeps its value; null is not a value these fields can take.
        if value is None:
            raise ValueError("cannot be null")
        return value


@router.get("/departments")
async def read_departments(
    session: DatabaseSession, scope: CurrentScope
) -> list[DepartmentResponse]:
    departments = await list_departments(session, scope)
    return [DepartmentResponse.model_validate(department) for department in departments]


@router.post("/departments", status_code=status.HTTP_201_CREATED)
async def create_department(
    department_request: DepartmentRequest, session: DatabaseSession, scope: CurrentScope
) -> DepartmentResponse:
    department = await hierarchy_edits.create_department(session, scope, department_request.name)
    await session.commit()
    return DepartmentResponse.model_validate(department)


@router.patch("/departments/{department_id}")
async def update_department(
    department_id: int,
    department_request: DepartmentRequest,
    session: DatabaseSession,
    scope: CurrentScope,
) -> DepartmentResponse:
    department = await hierarchy_edits.rename_department(
        session, scope, department_id, department_request.name
    )
    await session.commit()
    return DepartmentResponse.model_validate(department)


@router.get("/teams")
async def read_teams(session: DatabaseSession, scope: CurrentScope) -> list[TeamResponse]:
    teams = await list_teams(session, scope)
    return [TeamResponse.model_validate(team) for team in teams]


@router.post("/teams", status_code=status.HTTP_201_CREATED)
async def create_team(
    team_create: TeamCreate, session: DatabaseSession, scope: CurrentScope
) -> TeamResponse:
    team = await hierarchy_edits.create_team(session, scope, **team_create.model_dump())
    await session.commit()
    return TeamResponse.model_validate(team)


@router.patch("/teams/{team_id}")
async def update_team(
    team_id: int, team_update: TeamUpdate, session: DatabaseSession, scope: CurrentScope
) -> TeamResponse:
    changes = team_update.model_dump(exclude_unset=True)
    team = await hierarchy_edits.update_team(session, scope, team_id, changes)
    await session.commit()
    return TeamResponse.model_validate(team)
