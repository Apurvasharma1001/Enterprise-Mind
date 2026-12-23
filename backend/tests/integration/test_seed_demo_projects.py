from collections.abc import AsyncIterator, Awaitable, Callable
from functools import partial

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Project,
    ProjectMember,
    ProjectRepository,
    ProjectStatus,
    Repository,
    Team,
    User,
)
from app.events.topics import Topic
from app.github.client import GitHubClient
from scripts.seed_demo_projects import ProjectSeed, SeedNotApplicable, seed_project
from tests.github_replies import repository_body
from tests.recording_channel import RecordingChannel
from tests.recording_producer import RecordingProducer

pytestmark = pytest.mark.anyio

type SeedProject = Callable[[ProjectSeed], Awaitable[list[str]]]


def project_seed(**changes: object) -> ProjectSeed:
    return ProjectSeed.model_validate(
        {
            "team": "Payments",
            "name": "Payment Service",
            "description": "Card payments of the web shop",
            "declared_status": "in_progress",
            "declared_progress": 80,
            "members": ["vikram.singh@technova.test", "priya.nair@technova.test"],
            "repositories": [
                "https://github.com/octocat/Hello-World",
                "https://github.com/octocat/Spoon-Knife",
            ],
        }
        | changes
    )


def answer_for_any_repository(request: httpx.Request) -> httpx.Response:
    """Answer GET /repos/{owner}/{name} with a public repository of that name."""
    name = request.url.path.split("/")[-1]
    body = repository_body(
        id=int.from_bytes(name.encode()[:4]),
        name=name,
        html_url=f"https://github.com/octocat/{name}",
    )
    return httpx.Response(200, json=body)


@pytest.fixture
async def seed(
    session: AsyncSession, producer: RecordingProducer, status_channel: RecordingChannel
) -> AsyncIterator[SeedProject]:
    """Run the script's work for one project, against a GitHub that knows every repository."""
    transport = httpx.MockTransport(answer_for_any_repository)
    async with GitHubClient("test-token", transport=transport) as github:
        yield partial(seed_project, session, github, producer, status_channel)


async def list_member_ids(session: AsyncSession, project: Project) -> set[int]:
    query = select(ProjectMember.user_id).where(ProjectMember.project_id == project.id)
    return set(await session.scalars(query))


async def list_linked_names(session: AsyncSession, project: Project) -> set[str]:
    query = (
        select(Repository.name)
        .join(ProjectRepository, ProjectRepository.repository_id == Repository.id)
        .where(ProjectRepository.project_id == project.id)
    )
    return set(await session.scalars(query))


async def test_seed_adds_a_project_in_the_name_of_its_first_member(
    session: AsyncSession,
    seed: SeedProject,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
) -> None:
    assert await seed(project_seed()) == ["octocat/Hello-World", "octocat/Spoon-Knife"]

    project = (await session.scalars(select(Project))).one()
    assert project.team_id == demo_teams["Payments"].id
    assert project.created_by == demo_users["Vikram"].id
    assert project.declared_status is ProjectStatus.IN_PROGRESS
    assert project.declared_progress == 80
    member_ids = await list_member_ids(session, project)
    assert member_ids == {demo_users["Vikram"].id, demo_users["Priya"].id}
    assert await list_linked_names(session, project) == {"Hello-World", "Spoon-Knife"}


async def test_seed_requests_a_sync_of_each_repository_it_links(
    seed: SeedProject, demo_users: dict[str, User], producer: RecordingProducer
) -> None:
    await seed(project_seed())

    assert [topic for topic, _ in producer.sent] == [Topic.SYNC_REQUESTED, Topic.SYNC_REQUESTED]


async def test_second_run_changes_nothing(
    session: AsyncSession,
    seed: SeedProject,
    demo_users: dict[str, User],
    producer: RecordingProducer,
) -> None:
    await seed(project_seed())
    producer.sent.clear()

    # GitHub ignores letter case, so this address names a repository that is already linked.
    repositories = ["https://github.com/octocat/HELLO-world"]
    assert await seed(project_seed(repositories=repositories)) == []
    assert producer.sent == []
    assert len((await session.scalars(select(Project))).all()) == 1


async def test_existing_project_keeps_what_it_says_and_gets_what_it_lacks(
    session: AsyncSession,
    seed: SeedProject,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
) -> None:
    project = demo_projects["Payment Gateway"]

    linked_now = await seed(
        project_seed(
            name="Payment Gateway",
            repositories=[
                "https://github.com/technova/payment-gateway",
                "https://github.com/octocat/Spoon-Knife",
            ],
        )
    )

    assert linked_now == ["octocat/Spoon-Knife"]
    assert await list_linked_names(session, project) == {"payment-gateway", "Spoon-Knife"}
    member_ids = await list_member_ids(session, project)
    assert member_ids == {demo_users["Vikram"].id, demo_users["Priya"].id}
    await session.refresh(project)
    assert project.description is None
    assert project.declared_status is ProjectStatus.PLANNED


async def test_first_member_from_another_team_stops_the_seed(
    session: AsyncSession, seed: SeedProject, demo_users: dict[str, User]
) -> None:
    with pytest.raises(SeedNotApplicable, match="is not in the team Payments"):
        await seed(project_seed(members=["rohan.das@technova.test"]))

    assert (await session.scalars(select(Project))).all() == []


async def test_seed_needs_the_hierarchy(seed: SeedProject) -> None:
    with pytest.raises(SeedNotApplicable, match="load the hierarchy seed first"):
        await seed(project_seed())
