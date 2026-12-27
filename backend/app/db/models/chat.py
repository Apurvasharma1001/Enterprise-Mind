from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Identity, Integer, Text, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base, build_text_enum


class ChatSession(Base):
    """A conversation of one person: questions that belong together, with their answers."""

    __tablename__ = "chat_sessions"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))


class ChatMessage(Base):
    """A question and its answer, which is missing if a service failed or the person left."""

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    chat_session_id: Mapped[int] = mapped_column(ForeignKey("chat_sessions.id"))
    question: Mapped[str] = mapped_column(Text)
    # The question in full: as the Memory Agent has written it (D-64), or the same if it began the
    # chat. Missing together with the answer.
    complete_question: Mapped[str | None] = mapped_column(Text)
    # What the person could see when they asked. Whoever has lost one of these teams since then
    # may no longer read the answer (D-63).
    scope_team_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # JSON and not JSONB, which refuses the NUL character that a file can hold.
    statements: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    # What each step of the workflow did (FR-64). It is only ever read as a whole.
    trace: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)


class AnswerCitation(Base):
    """A piece of evidence that an answer names, as it was when the answer was written."""

    __tablename__ = "answer_citations"

    message_id: Mapped[int] = mapped_column(ForeignKey("chat_messages.id"), primary_key=True)
    # As the statements name it, such as "E2".
    number: Mapped[str] = mapped_column(Text, primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    # The file and its lines, or None for a fact.
    place: Mapped[str | None] = mapped_column(Text)


class Rating(StrEnum):
    HELPFUL = "helpful"
    NOT_HELPFUL = "not_helpful"


class AnswerFeedback(Base):
    """What the person who asked thinks of an answer, stored for the evaluation (FR-45)."""

    __tablename__ = "answer_feedback"

    message_id: Mapped[int] = mapped_column(ForeignKey("chat_messages.id"), primary_key=True)
    rating: Mapped[Rating] = mapped_column(build_text_enum(Rating, "rating"))
    comment: Mapped[str | None] = mapped_column(Text)
