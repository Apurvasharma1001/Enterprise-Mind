from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from neo4j import AsyncDriver
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.contributors import Contributor
from app.api.dependencies import get_edit_session, get_knowledge_graph
from app.db.models import Project, Repository, Team, User
from app.knowledge.graph_writer import copy_to_graph
from app.knowledge.postgres_writer import replace_contributors
from tests.github_replies import FakeGitHub
from tests.graph_reads import read_connections

pytestmark = pytest.mark.anyio

AuthHeader = Callable[[User], dict[str, str]]

AUTUMN = datetime(2026, 10, 5, tzinfo=UTC)


@pytest.fixture
def app(app: FastAPI, graph: AsyncDriver) -> FastAPI:
    """The app, whose edits reach the graph as they do outside the tests."""
    del app.dependency_overrides[get_edit_session]
    app.dependency_overrides[get_knowledge_graph] = lambda: graph
    return app


async def test_new_project_is_connected_to_its_team_and_its_first_member(
    client: AsyncClient,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    auth_header: AuthHeader,
) -> None:
    new_project = {"team_id": demo_teams["Platform"].id, "name": "Search"}

    await client.post("/api/projects", json=new_project, headers=auth_header(demo_users["Rohan"]))

    connections = await read_connections(graph)
    assert ("Platform", "OWNS", "Search") in connections
    assert ("Rohan Das", "WORKS_ON", "Search") in connections


async def test_linked_repository_is_connected_before_its_first_sync(
    client: AsyncClient,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    auth_header: AuthHeader,
    fake_github: FakeGitHub,
) -> None:
    await client.post(
        f"/api/projects/{demo_projects['Deploy Pipeline'].id}/repositories",
        json={"url": "https://github.com/octocat/Hello-World"},
        headers=auth_header(demo_users["Rohan"]),
    )

    linked = ("Deploy Pipeline", "HAS_REPOSITORY", "octocat/Hello-World")
    assert linked in await read_connections(graph)


async def test_unlinked_repository_and_former_member_are_no_longer_connected(
    client: AsyncClient,
    session: AsyncSession,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
    auth_header: AuthHeader,
) -> None:
    await copy_to_graph(graph, session)
    before = await read_connections(graph)
    project_url = f"/api/projects/{demo_projects['Deploy Pipeline'].id}"
    repository_id = linked_repositories["Deploy Pipeline"].id
    headers = auth_header(demo_users["Kavya"])

    await client.delete(f"{project_url}/repositories/{repository_id}", headers=headers)
    await client.delete(f"{project_url}/members/{demo_users['Rohan'].id}", headers=headers)

    assert set(before) - set(await read_connections(graph)) == {
        ("Deploy Pipeline", "HAS_REPOSITORY", "technova/deploy-pipeline"),
        ("Rohan Das", "WORKS_ON", "Deploy Pipeline"),
    }


async def test_registered_commit_address_connects_its_user_to_the_repository(
    client: AsyncClient,
    session: AsyncSession,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    linked_repositories: dict[str, Repository],
    auth_header: AuthHeader,
) -> None:
    author = Contributor("rohan", "rohan@home.test", None, 3, AUTUMN, AUTUMN, [])
    await replace_contributors(session, linked_repositories["Deploy Pipeline"].id, [author])

    await client.patch(
        "/api/me",
        json={"commit_emails": ["rohan@home.test"]},
        headers=auth_header(demo_users["Rohan"]),
    )

    contribution = ("Rohan Das", "CONTRIBUTED_TO", "technova/deploy-pipeline")
    assert contribution in await read_connections(graph)


async def test_refused_edit_leaves_the_graph_alone(
    client: AsyncClient,
    graph: AsyncDriver,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    auth_header: AuthHeader,
) -> None:
    response = await client.patch(
        f"/api/teams/{demo_teams['Platform'].id}",
        json={"name": "Core"},
        headers=auth_header(demo_users["Rohan"]),
    )

    assert response.status_code == 403
    assert await read_connections(graph) == []


async def test_edit_is_stored_while_neo4j_does_not_answer(
    app: FastAPI,
    client: AsyncClient,
    unreachable_graph: AsyncDriver,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    auth_header: AuthHeader,
    caplog: pytest.LogCaptureFixture,
) -> None:
    app.dependency_overrides[get_knowledge_graph] = lambda: unreachable_graph
    headers = auth_header(demo_users["Meera"])

    response = await client.patch(
        f"/api/teams/{demo_teams['Platform'].id}", json={"name": "Core"}, headers=headers
    )

    assert response.status_code == 200
    teams = (await client.get("/api/teams", headers=headers)).json()
    assert "Core" in [team["name"] for team in teams]
    assert "an edit did not reach the knowledge graph" in caplog.text
