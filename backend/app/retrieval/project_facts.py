"""Read the facts of a project that a user may see, with their evidence (FR-32 to FR-37, D-57).

Each function fills in queries of sql_templates.py. A project outside the scope gives the same as
one that does not exist.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.dataset_rules import DatasetKind
from app.analysis.known_technologies import TechnologyCategory
from app.auth.access_scope import AccessScope, require_scope
from app.db.models import ProjectStatus, Role
from app.db.repositories.hierarchy import list_users
from app.db.repositories.projects import get_project
from app.retrieval.evidence import Evidence, link_repository
from app.retrieval.sql_templates import (
    CHECKLIST_ITEMS,
    DATASETS,
    FILES,
    MILESTONES,
    PEOPLE,
    PLANNED_ISSUES,
    REPOSITORY_STATES,
    TECHNOLOGIES,
)


@dataclass(frozen=True)
class RepositoryFact:
    """How far a repository was at its last sync; nothing is known before the first one."""

    repository_name: str
    is_archived: bool
    # The last commit of a person on the default branch (D-50).
    last_commit_at: datetime | None
    pushed_at: datetime | None
    last_synced_at: datetime | None
    open_issues: int
    closed_issues: int
    latest_release: str | None
    released_at: datetime | None

    @property
    def url(self) -> str:
        return link_repository(self.repository_name)


@dataclass(frozen=True)
class MilestoneFact:
    repository_name: str
    title: str
    is_open: bool
    open_issues: int
    closed_issues: int
    due_on: datetime | None

    @property
    def url(self) -> str:
        """The address of the page on GitHub that lists the repository's milestones."""
        return link_repository(self.repository_name, "milestones")


@dataclass(frozen=True)
class PlannedIssueFact:
    """An open issue of an open milestone."""

    repository_name: str
    milestone: str
    number: int
    title: str

    @property
    def url(self) -> str:
        return link_repository(self.repository_name, f"issues/{self.number}")


@dataclass(frozen=True)
class ChecklistFact:
    text: str
    is_done: bool
    evidence: Evidence


@dataclass(frozen=True)
class ProjectState:
    """What its people declare about a project, and what its repositories show."""

    project_name: str
    declared_status: ProjectStatus
    declared_progress: int | None
    repositories: list[RepositoryFact]
    milestones: list[MilestoneFact]
    checklist_items: list[ChecklistFact]
    planned_issues: list[PlannedIssueFact]

    @property
    def last_commit_at(self) -> datetime | None:
        """The last commit in any of the repositories."""
        commits = [fact.last_commit_at for fact in self.repositories if fact.last_commit_at]
        return max(commits, default=None)


@dataclass(frozen=True)
class PersonFact:
    """A member that the project declares, an author of its commits, or both (FR-35)."""

    name: str
    # Both None for an author who is no user, or one that the asking user may not see.
    role: Role | None
    team_name: str | None
    is_declared_member: bool
    commit_count: int
    last_commit_at: datetime | None
    # The repositories that hold the person's commits.
    repository_names: list[str]


@dataclass(frozen=True)
class TechnologyFact:
    name: str
    category: TechnologyCategory
    version: str | None
    evidence: Evidence


@dataclass(frozen=True)
class DatasetFact:
    name: str
    kind: DatasetKind
    evidence: Evidence


@dataclass(frozen=True)
class FileFact:
    language: str | None
    size_bytes: int
    evidence: Evidence


async def read_project_state(
    session: AsyncSession, scope: AccessScope, project_id: int
) -> ProjectState | None:
    """Read what tells a project's status and completion (FR-32, FR-33)."""
    project = await get_project(session, scope, project_id)
    if project is None:
        return None
    repositories = await read_rows(session, scope, REPOSITORY_STATES, project_id=project_id)
    milestones = await read_rows(session, scope, MILESTONES, project_id=project_id)
    checklist_items = await read_rows(session, scope, CHECKLIST_ITEMS, project_id=project_id)
    planned_issues = await read_rows(session, scope, PLANNED_ISSUES, project_id=project_id)
    return ProjectState(
        project_name=project.name,
        declared_status=project.declared_status,
        declared_progress=project.declared_progress,
        repositories=[RepositoryFact(**row) for row in repositories],
        milestones=[MilestoneFact(**row) for row in milestones],
        checklist_items=[
            ChecklistFact(row["text"], row["is_done"], read_evidence(row))
            for row in checklist_items
        ],
        planned_issues=[PlannedIssueFact(**row) for row in planned_issues],
    )


async def list_people(
    session: AsyncSession, scope: AccessScope, project_id: int
) -> list[PersonFact]:
    """List a project's declared members, then the other authors of its commits (FR-35)."""
    visible_user_ids = [user.id for user in await list_users(session, scope)]
    rows = await read_rows(
        session, scope, PEOPLE, project_id=project_id, visible_user_ids=visible_user_ids
    )
    return [
        PersonFact(
            name=row["name"],
            role=Role(row["role"]) if row["role"] else None,
            team_name=row["team_name"],
            is_declared_member=row["is_declared_member"],
            commit_count=row["commit_count"],
            last_commit_at=row["last_commit_at"],
            repository_names=row["repository_names"],
        )
        for row in rows
    ]


async def list_technologies(
    session: AsyncSession, scope: AccessScope, project_id: int
) -> list[TechnologyFact]:
    """List what a project's manifests and GitHub's language statistics name (FR-34)."""
    rows = await read_rows(session, scope, TECHNOLOGIES, project_id=project_id)
    return [
        TechnologyFact(
            row["name"], TechnologyCategory(row["category"]), row["version"], read_evidence(row)
        )
        for row in rows
    ]


async def list_datasets(
    session: AsyncSession, scope: AccessScope, project_id: int
) -> list[DatasetFact]:
    """List a project's datasets, once for each file that shows them (FR-37)."""
    rows = await read_rows(session, scope, DATASETS, project_id=project_id)
    return [DatasetFact(row["name"], DatasetKind(row["kind"]), read_evidence(row)) for row in rows]


async def list_files(
    session: AsyncSession,
    scope: AccessScope,
    project_id: int,
    language: str | None = None,
    folder: str | None = None,
) -> list[FileFact]:
    """List a project's files, or only those with a language or ending or in a folder (FR-36)."""
    rows = await read_rows(
        session,
        scope,
        FILES,
        project_id=project_id,
        language=language,
        folder=folder.strip("/") if folder else None,
    )
    return [FileFact(row["language"], row["size_bytes"], read_evidence(row)) for row in rows]


async def read_rows(
    session: AsyncSession, scope: AccessScope, template: str, **parameters: object
) -> list[dict[str, Any]]:
    """Run a template for the teams in scope and return its rows by column name."""
    require_scope(scope)
    result = await session.execute(text(template), {"team_ids": list(scope.team_ids), **parameters})
    return [row._asdict() for row in result]


def read_evidence(row: dict[str, Any]) -> Evidence:
    # Only datasets and checklist items have a line.
    return Evidence(row["repository_name"], row["revision"], row["path"], row.get("line"))
