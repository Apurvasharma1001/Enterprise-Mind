from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import CurrentScope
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


@router.get("/departments")
async def read_departments(
    session: DatabaseSession, scope: CurrentScope
) -> list[DepartmentResponse]:
    departments = await list_departments(session, scope)
    return [DepartmentResponse.model_validate(department) for department in departments]


@router.get("/teams")
async def read_teams(session: DatabaseSession, scope: CurrentScope) -> list[TeamResponse]:
    teams = await list_teams(session, scope)
    return [TeamResponse.model_validate(team) for team in teams]
