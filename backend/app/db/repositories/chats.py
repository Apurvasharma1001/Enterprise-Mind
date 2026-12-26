"""A person's own questions and answers, and the audit log of all questions (FR-53, D-63)."""

from typing import Any, NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import AccessScope, require_scope
from app.db.models import AuditEntry, ChatMessage, ChatSession
from app.db.repositories.hierarchy_edits import NotInScope


class StoredQuestion(NamedTuple):
    message: ChatMessage
    audit_entry: AuditEntry


async def add_question(
    session: AsyncSession, scope: AccessScope, question: str, chat_session_id: int | None
) -> StoredQuestion:
    """Add a question to the audit log and to one of the user's chats, or to a new one."""
    require_scope(scope)
    if chat_session_id is None:
        chat_session = ChatSession(user_id=scope.user_id)
        session.add(chat_session)
        await session.flush()
    else:
        chat_session = await find_chat_session(session, scope, chat_session_id)
    team_ids = sorted(scope.team_ids)
    message = ChatMessage(
        chat_session_id=chat_session.id, question=question, scope_team_ids=team_ids
    )
    audit_entry = AuditEntry(
        user_id=scope.user_id, question=question, scope_team_ids=team_ids, returned_item_ids=[]
    )
    session.add_all([message, audit_entry])
    await session.flush()
    return StoredQuestion(message, audit_entry)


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


async def find_trace(
    session: AsyncSession, scope: AccessScope, message_id: int
) -> list[dict[str, Any]]:
    """Return what each step of an answer did, only to the person who asked the question."""
    require_scope(scope)
    query = (
        select(ChatMessage.trace)
        .join(ChatSession, ChatSession.id == ChatMessage.chat_session_id)
        .where(
            ChatMessage.id == message_id,
            ChatSession.user_id == scope.user_id,
            # The steps show evidence, which can come from any team that the person saw then.
            ChatMessage.scope_team_ids.contained_by(list(scope.team_ids)),
        )
    )
    trace = await session.scalar(query)
    if trace is None:
        raise NotInScope("Answer not found")
    return trace
