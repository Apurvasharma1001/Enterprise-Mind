"""A person's own questions, answers and ratings, and the audit log of all (FR-45, FR-53, D-63)."""

from dataclasses import dataclass
from typing import Any, NamedTuple

from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import AccessScope, require_scope
from app.db.models import AnswerFeedback, AuditEntry, ChatMessage, ChatSession, Rating
from app.db.repositories.hierarchy_edits import NotInScope

# Mostly a question goes on from the last one, which was written in full itself. The others are for
# "the first project", or for when the last one was about something else.
MOST_EARLIER_QUESTIONS = 3


@dataclass(frozen=True)
class EarlierQuestion:
    """A question that was asked before in the same chat, in full, and the text of its answer."""

    question: str
    # Empty if a service failed or the person left.
    answer: str


class StoredQuestion(NamedTuple):
    message: ChatMessage
    audit_entry: AuditEntry
    earlier_questions: list[EarlierQuestion]


async def add_question(
    session: AsyncSession, scope: AccessScope, question: str, chat_session_id: int | None
) -> StoredQuestion:
    """Add a question to the audit log and to one of the user's chats, or to a new one."""
    require_scope(scope)
    earlier_questions: list[EarlierQuestion] = []
    if chat_session_id is None:
        chat_session = ChatSession(user_id=scope.user_id)
        session.add(chat_session)
        await session.flush()
    else:
        chat_session = await find_chat_session(session, scope, chat_session_id)
        earlier_questions = await list_earlier_questions(session, scope, chat_session_id)
    team_ids = sorted(scope.team_ids)
    message = ChatMessage(
        chat_session_id=chat_session.id, question=question, scope_team_ids=team_ids
    )
    audit_entry = AuditEntry(
        user_id=scope.user_id, question=question, scope_team_ids=team_ids, returned_item_ids=[]
    )
    session.add_all([message, audit_entry])
    await session.flush()
    return StoredQuestion(message, audit_entry, earlier_questions)


async def find_chat_session(
    session: AsyncSession, scope: AccessScope, chat_session_id: int
) -> ChatSession:
    require_scope(scope)
    query = select(ChatSession).where(
        ChatSession.id == chat_session_id, ChatSession.user_id == scope.user_id
    )
    chat_session = await session.scalar(query)
    if chat_session is None:
        raise NotInScope("Chat not found")
    return chat_session


async def list_earlier_questions(
    session: AsyncSession, scope: AccessScope, chat_session_id: int
) -> list[EarlierQuestion]:
    """List the last questions of one of the user's chats, the latest at the end."""
    require_scope(scope)
    query = (
        select(
            func.coalesce(ChatMessage.complete_question, ChatMessage.question),
            ChatMessage.statements,
        )
        .where(ChatMessage.chat_session_id == chat_session_id, may_read(scope))
        .order_by(ChatMessage.id.desc())
        .limit(MOST_EARLIER_QUESTIONS)
    )
    return [
        EarlierQuestion(question, " ".join(each["sentence"] for each in statements or []))
        for question, statements in reversed((await session.execute(query)).all())
    ]


async def find_trace(
    session: AsyncSession, scope: AccessScope, message_id: int
) -> list[dict[str, Any]]:
    """Return what each step of an answer did, only to the person who asked the question."""
    require_scope(scope)
    query = select(ChatMessage.trace).where(ChatMessage.id == message_id, may_read(scope))
    trace = await session.scalar(query)
    if trace is None:
        raise NotInScope("Answer not found")
    return trace


async def rate_answer(
    session: AsyncSession, scope: AccessScope, message_id: int, rating: Rating, comment: str | None
) -> None:
    """Store what the person who asked thinks of an answer, in place of what they said before."""
    require_scope(scope)
    query = select(ChatMessage.id).where(
        ChatMessage.id == message_id, may_read(scope), ChatMessage.statements.is_not(None)
    )
    if await session.scalar(query) is None:
        raise NotInScope("Answer not found")
    feedback = {"rating": rating, "comment": comment}
    await session.execute(
        insert(AnswerFeedback)
        .values(message_id=message_id, **feedback)
        .on_conflict_do_update(index_elements=[AnswerFeedback.message_id], set_=feedback)
    )


def may_read(scope: AccessScope) -> ColumnElement[bool]:
    """Say for a question whether the user asked it and may still read its answer."""
    own_chats = select(ChatSession.id).where(ChatSession.user_id == scope.user_id)
    return and_(
        ChatMessage.chat_session_id.in_(own_chats),
        # An answer shows evidence, which can come from any team that the person saw then.
        ChatMessage.scope_team_ids.contained_by(list(scope.team_ids)),
    )
