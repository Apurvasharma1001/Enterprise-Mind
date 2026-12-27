"""Ratings of answers, stored for the evaluation (FR-45, D-64)."""

from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.ask import TEXT_MAX_LENGTH
from app.auth.access_scope import resolve_access_scope
from app.db.models import AnswerFeedback, ChatMessage, Rating, Role, Team, User
from app.db.repositories.chats import add_question

pytestmark = pytest.mark.anyio

type RateAs = Callable[..., Awaitable[Response]]


@pytest.fixture
async def answer_of_kavya(session: AsyncSession, demo_users: dict[str, User]) -> ChatMessage:
    scope = await resolve_access_scope(session, demo_users["Kavya"])
    message = (await add_question(session, scope, "What is Payment Gateway?", None)).message
    message.statements = [{"sentence": "It takes payments.", "sources": ["E1"]}]
    await session.commit()
    return message


@pytest.fixture
def rate_as(
    client: AsyncClient,
    demo_users: dict[str, User],
    auth_header: Callable[[User], dict[str, str]],
    answer_of_kavya: ChatMessage,
) -> RateAs:
    """Return a function that rates Kavya's answer, or another one, as a user by first name."""
    kavyas_message_id = answer_of_kavya.id

    async def rate(first_name: str, message_id: int | None = None, **feedback: Any) -> Response:
        return await client.post(
            f"/api/ask/{message_id or kavyas_message_id}/feedback",
            json=feedback,
            headers=auth_header(demo_users[first_name]),
        )

    return rate


async def read_feedback(session: AsyncSession) -> list[tuple[Rating, str | None]]:
    # What the request has not committed is lost when it ends.
    await session.rollback()
    feedback = await session.scalars(select(AnswerFeedback))
    return [(each.rating, each.comment) for each in feedback]


async def test_person_who_asked_can_rate_the_answer_and_change_the_rating(
    rate_as: RateAs, session: AsyncSession
) -> None:
    first = await rate_as("Kavya", rating="not_helpful", comment=" It names no provider. ")
    after_the_first = await read_feedback(session)
    second = await rate_as("Kavya", rating="helpful")

    assert (first.status_code, second.status_code) == (204, 204)
    assert after_the_first == [(Rating.NOT_HELPFUL, "It names no provider.")]
    # The comment belonged to the first rating.
    assert await read_feedback(session) == [(Rating.HELPFUL, None)]


async def test_nobody_else_can_rate_an_answer(rate_as: RateAs, session: AsyncSession) -> None:
    replies = [await rate_as(first_name, rating="helpful") for first_name in ("Rohan", "Meera")]
    replies.append(await rate_as("Rohan", message_id=1_000_000, rating="helpful"))

    for reply in replies:
        assert (reply.status_code, reply.json()) == (404, {"detail": "Answer not found"})
    assert await read_feedback(session) == []


async def test_supervisor_who_loses_a_team_can_no_longer_rate_an_answer_from_before(
    rate_as: RateAs, session: AsyncSession, demo_users: dict[str, User], demo_teams: dict[str, Team]
) -> None:
    successor = User(
        email="new.supervisor@technova.test",
        full_name="New Supervisor",
        role=Role.SUPERVISOR,
        department_id=demo_users["Kavya"].department_id,
    )
    session.add(successor)
    await session.flush()
    demo_teams["Payments"].supervisor_id = successor.id
    await session.flush()

    assert (await rate_as("Kavya", rating="helpful")).status_code == 404


async def test_question_without_an_answer_cannot_be_rated(
    rate_as: RateAs, session: AsyncSession, demo_users: dict[str, User]
) -> None:
    scope = await resolve_access_scope(session, demo_users["Kavya"])
    unanswered = (await add_question(session, scope, "What is Hello World?", None)).message
    await session.commit()

    assert (await rate_as("Kavya", unanswered.id, rating="helpful")).status_code == 404


@pytest.mark.parametrize(
    "feedback",
    [
        {},
        {"rating": "good"},
        {"rating": "helpful", "comment": " "},
        {"rating": "helpful", "comment": "x" * (TEXT_MAX_LENGTH + 1)},
        {"rating": "helpful", "comment": "Why\0?"},
    ],
)
async def test_rating_has_to_be_one_of_the_two_and_a_comment_has_to_say_something(
    rate_as: RateAs, feedback: dict[str, str]
) -> None:
    assert (await rate_as("Kavya", **feedback)).status_code == 422
