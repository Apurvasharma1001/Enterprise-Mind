"""What is known about a project, for its page (FR-62, D-66)."""

from datetime import UTC, datetime

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from app.analysis.dataset_rules import DatasetKind
from app.analysis.known_technologies import TechnologyCategory
from app.api.dependencies import DatabaseSession
from app.api.field_types import Id
from app.auth.dependencies import CurrentScope
from app.db.models import Role
from app.db.repositories.hierarchy_edits import NotInScope
from app.retrieval.project_estimates import (
    Activity,
    SignalName,
    estimate_completion,
    judge_activity,
)
from app.retrieval.project_facts import (
    list_datasets,
    list_files,
    list_people,
    list_technologies,
    read_project_state,
)

router = APIRouter(tags=["projects"])


class FactResponse(BaseModel):
    # Each reply takes its values from the dataclass of the same name, such as PersonFact.
    model_config = ConfigDict(from_attributes=True)


class EvidenceResponse(FactResponse):
    repository_name: str
    # The path of the file, with the line if one is known.
    place: str
    url: str


class CompletionSignalResponse(FactResponse):
    name: SignalName
    done: int
    total: int
    percentage: int


class CompletionEstimateResponse(FactResponse):
    percentage_range: tuple[int, int] | None
    signals: list[CompletionSignalResponse]


class RepositoryFactResponse(FactResponse):
    repository_name: str
    url: str
    is_archived: bool
    last_commit_at: datetime | None
    pushed_at: datetime | None
    last_synced_at: datetime | None
    open_issues: int
    closed_issues: int
    latest_release: str | None


class MilestoneFactResponse(FactResponse):
    repository_name: str
    title: str
    url: str
    is_open: bool
    due_on: datetime | None


class PlannedIssueFactResponse(FactResponse):
    repository_name: str
    milestone: str
    number: int
    title: str
    url: str


class ChecklistFactResponse(FactResponse):
    text: str
    is_done: bool
    evidence: EvidenceResponse


class PersonFactResponse(FactResponse):
    name: str
    role: Role | None
    team_name: str | None
    is_declared_member: bool
    commit_count: int
    last_commit_at: datetime | None


class TechnologyFactResponse(FactResponse):
    name: str
    category: TechnologyCategory
    version: str | None
    evidence: EvidenceResponse


class DatasetFactResponse(FactResponse):
    name: str
    kind: DatasetKind
    evidence: EvidenceResponse


class FileFactResponse(FactResponse):
    language: str | None
    evidence: EvidenceResponse


class ProjectFactsResponse(BaseModel):
    activity: Activity
    last_commit_at: datetime | None
    completion: CompletionEstimateResponse
    repositories: list[RepositoryFactResponse]
    milestones: list[MilestoneFactResponse]
    planned_issues: list[PlannedIssueFactResponse]
    checklist_items: list[ChecklistFactResponse]
    people: list[PersonFactResponse]
    technologies: list[TechnologyFactResponse]
    datasets: list[DatasetFactResponse]
    files: list[FileFactResponse]


@router.get("/projects/{project_id}/facts")
async def read_project_facts(
    project_id: Id, session: DatabaseSession, scope: CurrentScope
) -> ProjectFactsResponse:
    state = await read_project_state(session, scope, project_id)
    if state is None:
        raise NotInScope("Project not found")
    return ProjectFactsResponse(
        activity=judge_activity(state, datetime.now(UTC)),
        last_commit_at=state.last_commit_at,
        completion=estimate_completion(state),
        repositories=state.repositories,
        milestones=state.milestones,
        planned_issues=state.planned_issues,
        checklist_items=state.checklist_items,
        people=await list_people(session, scope, project_id),
        technologies=await list_technologies(session, scope, project_id),
        datasets=await list_datasets(session, scope, project_id),
        files=await list_files(session, scope, project_id),
    )
