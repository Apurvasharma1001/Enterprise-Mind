from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.contributors import Contributor
from app.db.models import Repository, RepositoryContributor, Team, User, UserCommitIdentity
from app.knowledge.contributor_links import link_contributors
from app.knowledge.postgres_writer import replace_contributors

pytestmark = pytest.mark.anyio

AuthHeader = Callable[[User], dict[str, str]]

COMMITTED_AT = datetime(2026, 12, 1, tzinfo=UTC)
# The demo seed registers each user's work address as their commit email.
ROHAN_WORK_EMAIL = "rohan.das@technova.test"
NOREPLY_EMAIL = "583231+octocat@users.noreply.github.com"
OUTSIDER_EMAIL = "someone@example.com"


def contributor(git_email: str, github_login: str | None = None) -> Contributor:
    return Contributor(
        git_name=git_email.split("@")[0],
        git_email=git_email,
        github_login=github_login,
        commit_count=1,
        first_commit_at=COMMITTED_AT,
        last_commit_at=COMMITTED_AT,
        modified_files=[],
    )


@pytest.fixture
async def repository(session: AsyncSession, demo_users: dict[str, User]) -> Repository:
    """A repository whose contributors were stored and linked, as the analysis-worker does."""
    repository = Repository(
        github_id=1,
        owner="technova",
        name="payments",
        url="https://github.com/technova/payments",
        default_branch="main",
        is_archived=False,
        stars=0,
        size_kb=100,
    )
    session.add(repository)
    await session.flush()
    contributors = [
        contributor(ROHAN_WORK_EMAIL),
        contributor(NOREPLY_EMAIL, "octocat"),
        contributor(OUTSIDER_EMAIL),
    ]
    await replace_contributors(session, repository.id, contributors)
    await link_contributors(session)
    await session.commit()
    return repository


async def read_links(session: AsyncSession) -> dict[str, int | None]:
    rows = await session.execute(
        select(RepositoryContributor.git_email, RepositoryContributor.user_id)
    )
    return {git_email: user_id for git_email, user_id in rows}


async def test_contributors_are_linked_by_commit_email_and_by_github_login(
    session: AsyncSession, repository: Repository, demo_users: dict[str, User]
) -> None:
    demo_users["Aditi"].github_username = "octocat"
    await session.flush()

    await link_contributors(session)

    assert await read_links(session) == {
        ROHAN_WORK_EMAIL: demo_users["Rohan"].id,
        NOREPLY_EMAIL: demo_users["Aditi"].id,
        OUTSIDER_EMAIL: None,
    }


async def test_registered_commit_email_wins_over_a_matching_github_login(
    session: AsyncSession, repository: Repository, demo_users: dict[str, User]
) -> None:
    demo_users["Aditi"].github_username = "octocat"
    session.add(UserCommitIdentity(email=NOREPLY_EMAIL, user_id=demo_users["Vikram"].id))
    await session.flush()

    await link_contributors(session)

    assert (await read_links(session))[NOREPLY_EMAIL] == demo_users["Vikram"].id


async def test_registering_a_commit_email_links_the_stored_contributors(
    client: AsyncClient,
    session: AsyncSession,
    repository: Repository,
    demo_users: dict[str, User],
    auth_header: AuthHeader,
) -> None:
    karan = demo_users["Karan"]

    response = await client.patch(
        "/api/me", json={"commit_emails": [OUTSIDER_EMAIL]}, headers=auth_header(karan)
    )

    assert response.status_code == 200
    assert (await read_links(session))[OUTSIDER_EMAIL] == karan.id


async def test_removing_a_commit_email_unlinks_its_contributors(
    client: AsyncClient,
    session: AsyncSession,
    repository: Repository,
    demo_users: dict[str, User],
    auth_header: AuthHeader,
) -> None:
    response = await client.patch(
        "/api/me", json={"commit_emails": []}, headers=auth_header(demo_users["Rohan"])
    )

    assert response.status_code == 200
    assert (await read_links(session))[ROHAN_WORK_EMAIL] is None


async def test_github_username_set_by_a_supervisor_links_the_noreply_contributors(
    client: AsyncClient,
    session: AsyncSession,
    repository: Repository,
    demo_users: dict[str, User],
    auth_header: AuthHeader,
) -> None:
    rohan = demo_users["Rohan"]

    response = await client.patch(
        f"/api/users/{rohan.id}",
        json={"github_username": "octocat"},
        headers=auth_header(demo_users["Kavya"]),
    )

    assert response.status_code == 200
    assert (await read_links(session))[NOREPLY_EMAIL] == rohan.id


async def test_new_user_with_a_github_username_is_linked_to_the_noreply_contributors(
    client: AsyncClient,
    session: AsyncSession,
    repository: Repository,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    auth_header: AuthHeader,
) -> None:
    new_member = {
        "email": "new.member@technova.test",
        "full_name": "New Member",
        "github_username": "octocat",
        "role": "member",
        "team_id": demo_teams["Platform"].id,
    }

    response = await client.post(
        "/api/users", json=new_member, headers=auth_header(demo_users["Kavya"])
    )

    assert response.status_code == 201
    assert (await read_links(session))[NOREPLY_EMAIL] == response.json()["id"]
