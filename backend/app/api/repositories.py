from datetime import datetime

from fastapi import APIRouter, status
from pydantic import BaseModel, ConfigDict, field_validator

from app.api.dependencies import (
    DatabaseSession,
    EditSession,
    GitHubApi,
    KafkaProducer,
    StatusChannel,
)
from app.api.field_types import Id
from app.auth.dependencies import CurrentScope
from app.db.models import SyncReason, SyncStatus
from app.db.repositories import project_edits, repository_links
from app.db.repositories.projects import list_project_repositories
from app.events.sync_requests import request_sync
from app.github.repository_url import parse_repository_url

router = APIRouter(tags=["repositories"])


class RepositoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    owner: str
    name: str
    url: str
    default_branch: str
    is_archived: bool
    pushed_at: datetime | None
    stars: int
    license: str | None
    size_kb: int
    sync_status: SyncStatus
    last_synced_sha: str | None
    last_synced_at: datetime | None


class RepositoryLinkRequest(BaseModel):
    url: str

    @field_validator("url")
    @classmethod
    def check_repository_url(cls, url: str) -> str:
        # InvalidRepositoryUrl is a ValueError, so a wrong address gets a 422 like other bad input,
        # before anything is sent to GitHub.
        parse_repository_url(url)
        return url


@router.get("/projects/{project_id}/repositories")
async def read_project_repositories(
    project_id: Id, session: DatabaseSession, scope: CurrentScope
) -> list[RepositoryResponse]:
    # A project outside the scope gets 404, as on its other routes.
    await project_edits.find_project(session, scope, project_id)
    repositories = await list_project_repositories(session, scope, project_id)
    return [RepositoryResponse.model_validate(repository) for repository in repositories]


@router.post("/projects/{project_id}/repositories", status_code=status.HTTP_201_CREATED)
async def link_repository(
    project_id: Id,
    link_request: RepositoryLinkRequest,
    session: EditSession,
    scope: CurrentScope,
    github: GitHubApi,
    producer: KafkaProducer,
    status_channel: StatusChannel,
) -> RepositoryResponse:
    reference = parse_repository_url(link_request.url)
    repository = await repository_links.link_repository(
        session, scope, github, project_id, reference
    )
    # The link and its sync job are committed together. A request Kafka does not take leaves
    # the link in place and shows the repository's sync as failed.
    await request_sync(session, producer, status_channel, repository, SyncReason.LINKED)
    return RepositoryResponse.model_validate(repository)


@router.delete(
    "/projects/{project_id}/repositories/{repository_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def unlink_repository(
    project_id: Id, repository_id: Id, session: EditSession, scope: CurrentScope
) -> None:
    await repository_links.unlink_repository(session, scope, project_id, repository_id)
    await session.commit()
