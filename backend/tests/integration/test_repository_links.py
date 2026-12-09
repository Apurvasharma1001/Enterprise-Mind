from collections.abc import Callable

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Project, Repository, SyncJob, SyncJobStatus, SyncReason, User
from app.events.topics import SyncRequested, Topic
from tests.github_replies import FakeGitHub, repository_body
from tests.recording_channel import RecordingChannel
from tests.recording_producer import RecordingProducer

pytestmark = pytest.mark.anyio

AuthHeader = Callable[[User], dict[str, str]]

HELLO_WORLD_URL = "https://github.com/octocat/Hello-World"


def repositories_url(project: Project) -> str:
    return f"/api/projects/{project.id}/repositories"


async def stored_repository_names(session: AsyncSession) -> list[str]:
    # Reads the columns, not Repository objects, so the values come from the database and not
    # from objects the session still holds from earlier requests.
    return list(await session.scalars(select(Repository.name)))


@pytest.mark.parametrize("first_name", ["Rohan", "Kavya"])
async def test_project_member_or_supervisor_links_a_public_repository(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
    fake_github: FakeGitHub,
    first_name: str,
) -> None:
    url = repositories_url(demo_projects["Deploy Pipeline"])
    headers = auth_header(demo_users[first_name])

    linked = await client.post(url, json={"url": HELLO_WORLD_URL}, headers=headers)

    assert linked.status_code == 201
    repository = linked.json()
    assert (repository["owner"], repository["name"]) == ("octocat", "Hello-World")
    assert repository["sync_status"] == "queued"
    assert [request.url.path for request in fake_github.requests] == ["/repos/octocat/Hello-World"]
    listed = await client.get(url, headers=headers)
    assert [item["id"] for item in listed.json()] == [repository["id"]]


async def test_linking_a_repository_saves_its_first_sync_job_and_requests_it(
    client: AsyncClient,
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
    fake_github: FakeGitHub,
    producer: RecordingProducer,
    status_channel: RecordingChannel,
) -> None:
    linked = await client.post(
        repositories_url(demo_projects["Deploy Pipeline"]),
        json={"url": HELLO_WORLD_URL},
        headers=auth_header(demo_users["Rohan"]),
    )

    job = (await session.execute(select(SyncJob.id, SyncJob.reason, SyncJob.status))).one()
    assert (job.reason, job.status) == (SyncReason.LINKED, SyncJobStatus.SYNCING)
    request = SyncRequested(repository_id=linked.json()["id"], sync_job_id=job.id)
    assert producer.sent == [(Topic.SYNC_REQUESTED, request)]
    assert status_channel.announced == [linked.json()["id"]]


async def test_link_whose_sync_request_kafka_does_not_take_shows_the_sync_failed(
    client: AsyncClient,
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
    fake_github: FakeGitHub,
    producer: RecordingProducer,
    status_channel: RecordingChannel,
) -> None:
    producer.unreachable = True

    linked = await client.post(
        repositories_url(demo_projects["Deploy Pipeline"]),
        json={"url": HELLO_WORLD_URL},
        headers=auth_header(demo_users["Rohan"]),
    )

    assert linked.status_code == 201
    assert linked.json()["sync_status"] == "failed"
    job = (await session.execute(select(SyncJob.status, SyncJob.error))).one()
    assert job.status == SyncJobStatus.FAILED
    assert job.error is not None
    assert job.error.startswith("the sync request could not be sent")
    assert status_channel.announced == [linked.json()["id"]]


@pytest.mark.parametrize(("first_name", "status_code"), [("Aditi", 403), ("Vikram", 404)])
async def test_link_the_user_may_not_make_sends_nothing_to_github(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
    fake_github: FakeGitHub,
    first_name: str,
    status_code: int,
) -> None:
    response = await client.post(
        repositories_url(demo_projects["Deploy Pipeline"]),
        json={"url": HELLO_WORLD_URL},
        headers=auth_header(demo_users[first_name]),
    )

    assert response.status_code == status_code
    assert fake_github.requests == []


async def test_repository_linked_by_two_teams_is_stored_once_with_fresh_facts(
    client: AsyncClient,
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
    fake_github: FakeGitHub,
) -> None:
    deploy_link = await client.post(
        repositories_url(demo_projects["Deploy Pipeline"]),
        json={"url": HELLO_WORLD_URL},
        headers=auth_header(demo_users["Rohan"]),
    )
    fake_github.body = repository_body(stargazers_count=81)
    sales_link = await client.post(
        repositories_url(demo_projects["Sales Dashboard"]),
        json={"url": HELLO_WORLD_URL},
        headers=auth_header(demo_users["Karan"]),
    )

    assert deploy_link.json()["id"] == sales_link.json()["id"]
    assert await stored_repository_names(session) == ["Hello-World"]
    assert list(await session.scalars(select(Repository.stars))) == [81]


async def test_unlinked_repository_leaves_the_project_but_stays_stored(
    client: AsyncClient,
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
    fake_github: FakeGitHub,
) -> None:
    url = repositories_url(demo_projects["Deploy Pipeline"])
    headers = auth_header(demo_users["Rohan"])
    linked = await client.post(url, json={"url": HELLO_WORLD_URL}, headers=headers)

    removed = await client.delete(f"{url}/{linked.json()['id']}", headers=headers)

    assert removed.status_code == 204
    assert (await client.get(url, headers=headers)).json() == []
    assert await stored_repository_names(session) == ["Hello-World"]


async def test_repository_is_unlinked_only_from_a_project_that_links_it(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
    fake_github: FakeGitHub,
) -> None:
    headers = auth_header(demo_users["Kavya"])
    linked = await client.post(
        repositories_url(demo_projects["Payment Gateway"]),
        json={"url": HELLO_WORLD_URL},
        headers=headers,
    )

    response = await client.delete(
        f"{repositories_url(demo_projects['Deploy Pipeline'])}/{linked.json()['id']}",
        headers=headers,
    )

    assert response.status_code == 404


async def test_repositories_of_a_project_outside_the_scope_are_not_found(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
) -> None:
    response = await client.get(
        repositories_url(demo_projects["Sales Dashboard"]), headers=auth_header(demo_users["Rohan"])
    )

    assert response.status_code == 404


async def test_linking_a_repository_twice_is_a_conflict(
    client: AsyncClient,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
    fake_github: FakeGitHub,
) -> None:
    url = repositories_url(demo_projects["Deploy Pipeline"])
    headers = auth_header(demo_users["Rohan"])
    await client.post(url, json={"url": HELLO_WORLD_URL}, headers=headers)

    response = await client.post(url, json={"url": f"{HELLO_WORLD_URL}.git"}, headers=headers)

    assert response.status_code == 409
    assert response.json() == {"detail": "This repository is already linked to the project"}
