"""What the next question of a chat can go on from (FR-43, D-64)."""

from collections.abc import Awaitable, Callable

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import AccessScope, resolve_access_scope
from app.db.models import ChatMessage, Role, Team, User
from app.db.repositories.chats import (
    MOST_EARLIER_QUESTIONS,
    EarlierQuestion,
    add_question,
    list_earlier_questions,
)

pytestmark = pytest.mark.anyio

type AskAndAnswer = Callable[..., Awaitable[ChatMessage]]


@pytest.fixture
def ask_and_answer(session: AsyncSession) -> AskAndAnswer:
    """Return a function that stores a question and the answer "Done.", as the API does."""

    async def store(
        scope: AccessScope, question: str, chat_session_id: int | None = None, in_full: str = ""
    ) -> ChatMessage:
        message = (await add_question(session, scope, question, chat_session_id)).message
        message.complete_question = in_full or question
        message.statements = [{"sentence": "Done.", "sources": []}]
        await session.flush()
        return message

    return store


async def test_next_question_gets_the_last_ones_of_its_chat_in_full_with_their_answers(
    session: AsyncSession, demo_users: dict[str, User], ask_and_answer: AskAndAnswer
) -> None:
    scope = await resolve_access_scope(session, demo_users["Rohan"])
    chat = (await ask_and_answer(scope, "What is Deploy Pipeline?")).chat_session_id
    for number in range(MOST_EARLIER_QUESTIONS):
        await ask_and_answer(scope, "And now?", chat, f"Who works on Deploy Pipeline {number}?")
    await ask_and_answer(scope, "Who works on Hello World in another chat?")

    stored = await add_question(session, scope, "Why?", chat)

    assert stored.earlier_questions == [
        EarlierQuestion("Who works on Deploy Pipeline 0?", "Done."),
        EarlierQuestion("Who works on Deploy Pipeline 1?", "Done."),
        EarlierQuestion("Who works on Deploy Pipeline 2?", "Done."),
    ]


async def test_first_question_of_a_chat_goes_on_from_nothing(
    session: AsyncSession, demo_users: dict[str, User], ask_and_answer: AskAndAnswer
) -> None:
    scope = await resolve_access_scope(session, demo_users["Rohan"])
    await ask_and_answer(scope, "What is Deploy Pipeline?")

    assert (await add_question(session, scope, "Who works on it?", None)).earlier_questions == []


async def test_question_that_got_no_answer_still_counts_as_it_was_asked(
    session: AsyncSession, demo_users: dict[str, User]
) -> None:
    scope = await resolve_access_scope(session, demo_users["Rohan"])
    unanswered = (await add_question(session, scope, "Who works on Deploy Pipeline?", None)).message

    stored = await add_question(session, scope, "Is it done?", unanswered.chat_session_id)

    assert stored.earlier_questions == [EarlierQuestion("Who works on Deploy Pipeline?", "")]


async def test_nobody_else_can_go_on_from_a_chat(
    session: AsyncSession, demo_users: dict[str, User], ask_and_answer: AskAndAnswer
) -> None:
    rohan_scope = await resolve_access_scope(session, demo_users["Rohan"])
    chat = (await ask_and_answer(rohan_scope, "What is Deploy Pipeline?")).chat_session_id

    for first_name in ("Kavya", "Meera"):
        scope = await resolve_access_scope(session, demo_users[first_name])
        assert await list_earlier_questions(session, scope, chat) == []


async def test_supervisor_who_loses_a_team_goes_on_only_from_what_came_after_that(
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    ask_and_answer: AskAndAnswer,
) -> None:
    kavya = demo_users["Kavya"]
    with_both_teams = await resolve_access_scope(session, kavya)
    chat = (await ask_and_answer(with_both_teams, "What is Payment Gateway?")).chat_session_id
    before = await list_earlier_questions(session, with_both_teams, chat)
    successor = User(
        email="new.supervisor@technova.test",
        full_name="New Supervisor",
        role=Role.SUPERVISOR,
        department_id=kavya.department_id,
    )
    session.add(successor)
    await session.flush()
    demo_teams["Payments"].supervisor_id = successor.id
    await session.flush()
    with_one_team = await resolve_access_scope(session, kavya)

    # The answer can name people or files of the team that Kavya has lost.
    after = await list_earlier_questions(session, with_one_team, chat)
    await ask_and_answer(with_one_team, "What is Deploy Pipeline?", chat)
    later = await list_earlier_questions(session, with_one_team, chat)

    assert before == [EarlierQuestion("What is Payment Gateway?", "Done.")]
    assert after == []
    assert later == [EarlierQuestion("What is Deploy Pipeline?", "Done.")]
