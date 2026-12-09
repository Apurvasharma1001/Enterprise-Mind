import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Project, ProjectRepository, Repository
from scripts.request_sync import find_linked_repositories

pytestmark = pytest.mark.anyio


def repository_named(github_id: int, name: str) -> Repository:
    return Repository(
        github_id=github_id,
        owner="octocat",
        name=name,
        url=f"https://github.com/octocat/{name}",
        default_branch="main",
        is_archived=False,
        stars=0,
        size_kb=100,
    )


async def test_script_finds_only_repositories_that_a_project_links(
    session: AsyncSession, demo_projects: dict[str, Project]
) -> None:
    linked, unlinked = repository_named(1, "Hello-World"), repository_named(2, "Spoon-Knife")
    session.add_all([linked, unlinked])
    await session.flush()
    project_id = demo_projects["Deploy Pipeline"].id
    session.add(ProjectRepository(project_id=project_id, repository_id=linked.id))
    await session.flush()

    assert await find_linked_repositories(session, None) == [linked]
    assert await find_linked_repositories(session, "OCTOCAT/hello-world") == [linked]
    assert await find_linked_repositories(session, "octocat/Spoon-Knife") == []
