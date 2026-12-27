"""Questions, their answers and steps, and ratings (FR-30, FR-31, FR-45, FR-64, D-63, D-64)."""

import logging
from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.sse import EventSourceResponse, ServerSentEvent
from neo4j.exceptions import DriverError, Neo4jError
from pydantic import BaseModel, ConfigDict, StringConstraints
from qdrant_client.http.exceptions import ApiException
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.answer import Answer, TraceStep
from app.agents.state import Statement
from app.api.dependencies import AnswerConnections, DatabaseSession
from app.api.field_types import Id
from app.auth.dependencies import CurrentScope
from app.db.models import AnswerCitation, AuditEntry, ChatMessage, Rating
from app.db.repositories.chats import StoredQuestion, add_question, find_trace, rate_answer
from app.llm.ollama_client import LanguageModelFailed
from app.retrieval.evidence_pack import EvidenceItem
from app.retrieval.model_service_client import ModelServiceFailed

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ask", tags=["ask"])

# Far more than a question or a comment needs. The model's context also has to hold the evidence.
TEXT_MAX_LENGTH = 1000
WrittenText = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=TEXT_MAX_LENGTH,
        # PostgreSQL cannot store the NUL character.
        pattern=r"^[^\x00]*$",
    ),
]
SERVICE_FAILURES = (LanguageModelFailed, ModelServiceFailed, ApiException, DriverError, Neo4jError)
NOT_FINISHED = "The answer could not be completed, because a service failed. Please ask again."

# A stream begins with STARTED_EVENT and ends with SOURCES_EVENT, or with FAILED_EVENT.
STARTED_EVENT = "started"
STATEMENT_EVENT = "statement"
SOURCES_EVENT = "sources"
FAILED_EVENT = "failed"


class AskRequest(BaseModel):
    # Without an example, the docs page would suggest a chat with the id 0.
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"question": "How complete is the payment service?"}]}
    )

    question: WrittenText
    # The chat to continue; without one, a new chat begins.
    chat_session_id: Id | None = None


class AnswerStarted(BaseModel):
    chat_session_id: int
    message_id: int


class AnswerFailed(BaseModel):
    detail: str


class SourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    number: str
    text: str
    url: str
    place: str | None


class FeedbackRequest(BaseModel):
    rating: Rating
    comment: WrittenText | None = None


async def store_question(
    ask_request: AskRequest, session: DatabaseSession, scope: CurrentScope
) -> StoredQuestion:
    # A dependency runs before the stream begins, when a chat of somebody else can still get a
    # 404. The question is committed here, so the audit log has it even if its answer fails.
    stored = await add_question(session, scope, ask_request.question, ask_request.chat_session_id)
    await session.commit()
    return stored


@router.post("", response_class=EventSourceResponse)
async def answer_question(
    stored: Annotated[StoredQuestion, Depends(store_question)],
    session: DatabaseSession,
    scope: CurrentScope,
    connections: AnswerConnections,
) -> AsyncGenerator[ServerSentEvent, None]:
    """Send the ids of the question, each statement once it is checked, and at last the sources."""
    message = stored.message
    started = AnswerStarted(chat_session_id=message.chat_session_id, message_id=message.id)
    yield ServerSentEvent(data=started, event=STARTED_EVENT)
    answer = Answer(message.question, stored.earlier_questions)
    try:
        async for progress in answer.write(connections, scope):
            if isinstance(progress, Statement):
                yield ServerSentEvent(data=progress, event=STATEMENT_EVENT)
            elif "evidence" in progress.result:
                # The workflow waits meanwhile, so the log names the evidence before the model
                # reads it, even if the person leaves without an answer.
                await log_evidence(session, stored.audit_entry, answer.evidence)
    except SERVICE_FAILURES as error:
        logger.warning("message %s got no answer: %s", message.id, error)
        yield ServerSentEvent(data=AnswerFailed(detail=NOT_FINISHED), event=FAILED_EVENT)
        return
    citations = await store_answer(session, message, answer)
    sources = [SourceResponse.model_validate(citation) for citation in citations]
    yield ServerSentEvent(data=sources, event=SOURCES_EVENT)


async def log_evidence(
    session: AsyncSession, audit_entry: AuditEntry, evidence: dict[str, EvidenceItem]
) -> None:
    # A question can get evidence twice, when the facts hold no answer and a wider search follows.
    addresses = [*audit_entry.returned_item_ids, *(item.url for item in evidence.values())]
    audit_entry.returned_item_ids = list(dict.fromkeys(addresses))
    await session.commit()


async def store_answer(
    session: AsyncSession, message: ChatMessage, answer: Answer
) -> list[AnswerCitation]:
    # PostgreSQL cannot store the NUL character, which a file can hold and the model can copy.
    message.complete_question = answer.question.replace("\0", "")
    message.statements = [statement.model_dump() for statement in answer.statements]
    message.trace = [step.model_dump(mode="json") for step in answer.trace]
    citations = [
        AnswerCitation(
            message_id=message.id,
            number=number,
            text=item.text.replace("\0", ""),
            url=item.url,
            place=item.place,
        )
        for number, item in answer.sources.items()
    ]
    session.add_all(citations)
    await session.commit()
    return citations


@router.post("/{message_id}/feedback", status_code=status.HTTP_204_NO_CONTENT)
async def give_feedback(
    message_id: Id, feedback: FeedbackRequest, session: DatabaseSession, scope: CurrentScope
) -> None:
    """Rate an answer as the person who asked. A new rating takes the place of the last one."""
    await rate_answer(session, scope, message_id, feedback.rating, feedback.comment)
    await session.commit()


@router.get("/{message_id}/trace")
async def read_trace(
    message_id: Id, session: DatabaseSession, scope: CurrentScope
) -> list[TraceStep]:
    """Show the steps of an answer to the person who asked: what each one did, and when."""
    trace = await find_trace(session, scope, message_id)
    return [TraceStep.model_validate(step) for step in trace]
