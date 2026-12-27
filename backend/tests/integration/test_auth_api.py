from collections.abc import Callable

import pytest
from httpx import AsyncClient, Response
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.passwords import hash_password
from app.auth.refresh_tokens import REUSE_PERIOD, build_redis_key, issue_refresh_token
from app.db.models import Team, User

pytestmark = pytest.mark.anyio

AuthHeader = Callable[[User], dict[str, str]]

ROHAN_EMAIL = "rohan.das@technova.test"
PASSWORD = "correct horse battery staple"


async def give_password(session: AsyncSession, user: User) -> None:
    user.password_hash = hash_password(PASSWORD)
    await session.flush()


async def deactivate(session: AsyncSession, user: User) -> None:
    user.is_active = False
    await session.flush()


async def log_in(client: AsyncClient, email: str, password: str) -> Response:
    return await client.post("/api/auth/login", json={"email": email, "password": password})


async def use_refresh_token(client: AsyncClient, refresh_token: str) -> Response:
    return await client.post("/api/auth/refresh", json={"refresh_token": refresh_token})


async def test_login_returns_an_access_token_for_the_user(
    client: AsyncClient, session: AsyncSession, demo_users: dict[str, User]
) -> None:
    await give_password(session, demo_users["Rohan"])

    # Typed with capitals; addresses are stored and compared in lower case.
    response = await log_in(client, "Rohan.Das@TechNova.test", PASSWORD)

    assert response.status_code == 200
    access_token = response.json()["access_token"]
    me = await client.get("/api/me", headers={"Authorization": f"Bearer {access_token}"})
    assert me.json()["user"]["email"] == ROHAN_EMAIL


async def test_wrong_password_and_unknown_email_get_the_same_reply(
    client: AsyncClient, session: AsyncSession, demo_users: dict[str, User]
) -> None:
    await give_password(session, demo_users["Rohan"])

    wrong_password = await log_in(client, ROHAN_EMAIL, "wrong password")
    unknown_email = await log_in(client, "nobody@technova.test", PASSWORD)

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


async def test_user_without_a_password_cannot_log_in(
    client: AsyncClient, demo_users: dict[str, User]
) -> None:
    response = await log_in(client, ROHAN_EMAIL, PASSWORD)

    assert response.status_code == 401


async def test_deactivated_user_cannot_log_in(
    client: AsyncClient, session: AsyncSession, demo_users: dict[str, User]
) -> None:
    rohan = demo_users["Rohan"]
    await give_password(session, rohan)
    await deactivate(session, rohan)

    response = await log_in(client, ROHAN_EMAIL, PASSWORD)

    assert response.status_code == 401


async def test_refresh_token_is_replaced_and_runs_out_soon_after_its_use(
    client: AsyncClient, redis: Redis, demo_users: dict[str, User]
) -> None:
    refresh_token = await issue_refresh_token(redis, demo_users["Rohan"].id)

    # Several requests of one page can bring the same token.
    replies = [await use_refresh_token(client, refresh_token) for _ in range(3)]

    assert [reply.status_code for reply in replies] == [200, 200, 200]
    replacement = replies[0].json()["refresh_token"]
    reuse_period = REUSE_PERIOD.total_seconds()
    assert 0 < await redis.ttl(build_redis_key(refresh_token)) <= reuse_period
    assert await redis.ttl(build_redis_key(replacement)) > reuse_period
    assert (await use_refresh_token(client, replacement)).status_code == 200


async def test_logout_revokes_the_refresh_token(
    client: AsyncClient, redis: Redis, demo_users: dict[str, User]
) -> None:
    refresh_token = await issue_refresh_token(redis, demo_users["Rohan"].id)

    logout = await client.post("/api/auth/logout", json={"refresh_token": refresh_token})

    assert logout.status_code == 204
    assert (await use_refresh_token(client, refresh_token)).status_code == 401


async def test_deactivated_user_cannot_refresh(
    client: AsyncClient, session: AsyncSession, redis: Redis, demo_users: dict[str, User]
) -> None:
    rohan = demo_users["Rohan"]
    refresh_token = await issue_refresh_token(redis, rohan.id)
    await deactivate(session, rohan)

    response = await use_refresh_token(client, refresh_token)

    assert response.status_code == 401


async def test_me_needs_a_valid_access_token(client: AsyncClient) -> None:
    missing = await client.get("/api/me")
    invalid = await client.get("/api/me", headers={"Authorization": "Bearer not-a-token"})

    for response in (missing, invalid):
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_access_token_stops_working_when_the_user_is_deactivated(
    client: AsyncClient,
    session: AsyncSession,
    demo_users: dict[str, User],
    auth_header: AuthHeader,
) -> None:
    rohan = demo_users["Rohan"]
    headers = auth_header(rohan)
    await deactivate(session, rohan)

    response = await client.get("/api/me", headers=headers)

    assert response.status_code == 401


async def test_me_shows_the_user_and_their_scope(
    client: AsyncClient,
    session: AsyncSession,
    demo_users: dict[str, User],
    auth_header: AuthHeader,
) -> None:
    response = await client.get("/api/me", headers=auth_header(demo_users["Kavya"]))

    body = response.json()
    assert body["user"]["role"] == "supervisor"
    assert "password_hash" not in body["user"]
    scope_teams = await session.scalars(
        select(Team.name).where(Team.id.in_(body["scope"]["team_ids"]))
    )
    assert sorted(scope_teams) == ["Payments", "Platform"]


async def test_member_reads_only_their_part_of_the_hierarchy(
    client: AsyncClient, demo_users: dict[str, User], auth_header: AuthHeader
) -> None:
    headers = auth_header(demo_users["Rohan"])

    teams = await client.get("/api/teams", headers=headers)
    departments = await client.get("/api/departments", headers=headers)
    users = await client.get("/api/users", headers=headers)

    assert [team["name"] for team in teams.json()] == ["Platform"]
    assert [department["name"] for department in departments.json()] == ["Engineering"]
    assert {user["full_name"] for user in users.json()} == {
        "Aditi Rao",
        "Arjun Mehta",
        "Kavya Iyer",
        "Meera Krishnan",
        "Rohan Das",
    }
