"""Run the workflow for a question, and keep the answer and what each step did (FR-64, D-63)."""

import asyncio
import time
from collections.abc import AsyncGenerator, AsyncIterator, Sequence
from typing import Any, cast

from langgraph.types import TaskResultPayload
from pydantic import BaseModel

from app.agents.state import Statement
from app.agents.workflow import Connections, answer_workflow
from app.auth.access_scope import AccessScope
from app.db.repositories.chats import EarlierQuestion
from app.retrieval.evidence_pack import EvidenceItem


class TraceStep(BaseModel):
    """A finished step of the workflow: when it ran, and what it added to the state."""

    name: str
    # Counted from the start of the workflow.
    started_ms: int
    duration_ms: int
    result: dict[str, Any]


class Answer:
    """An answer while it is written: its statements, their evidence and the steps so far."""

    def __init__(self, question: str, earlier_questions: Sequence[EarlierQuestion] = ()) -> None:
        # Once the Memory Agent is done, this is the question in full.
        self.question = question
        self.earlier_questions = earlier_questions
        self.statements: list[Statement] = []
        self.evidence: dict[str, EvidenceItem] = {}
        self.trace: list[TraceStep] = []

    @property
    def sources(self) -> dict[str, EvidenceItem]:
        """The evidence that the statements name, in the order of its numbers."""
        named = {number for statement in self.statements for number in statement.sources}
        return {number: item for number, item in self.evidence.items() if number in named}

    async def write(
        self, connections: Connections, scope: AccessScope
    ) -> AsyncGenerator[Statement | TraceStep, None]:
        """Yield each statement as soon as it is checked, and each step as soon as it is done."""
        began_at = time.perf_counter()
        started_ms: dict[str, int] = {}
        workflow = answer_workflow.astream(
            {
                "question": self.question,
                "earlier_questions": self.earlier_questions,
                "scope": scope,
            },
            context=connections,
            stream_mode=["custom", "tasks"],
            version="v2",
        )
        async for part in cancel_only_once(workflow):
            now_ms = round((time.perf_counter() - began_at) * 1000)
            if part["type"] == "custom":
                self.statements.append(part["data"])
                yield part["data"]
            elif part["type"] == "tasks":
                # LangGraph reports each step twice: when it begins, and with its result at the end.
                task = part["data"]
                if "result" not in task:
                    started_ms[task["id"]] = now_ms
                    continue
                step = TraceStep(
                    name=task["name"],
                    started_ms=started_ms[task["id"]],
                    duration_ms=now_ms - started_ms[task["id"]],
                    result=cast(TaskResultPayload, task)["result"],
                )
                self.trace.append(step)
                self.question = step.result.get("question", self.question)
                self.evidence = step.result.get("evidence", self.evidence)
                yield step


async def cancel_only_once[Part](stream: AsyncIterator[Part]) -> AsyncGenerator[Part, None]:
    """Yield the parts of a stream, and stop the stream properly when the reader leaves."""
    while True:
        # When a reader leaves, the web framework cancels the request again and again until it ends.
        # The second time keeps LangGraph from stopping its steps, and the model would write on:
        # https://github.com/langchain-ai/langgraph/issues/5682. So the stream waits in a task of
        # its own, which the shield keeps from those cancellations and which is cancelled once.
        next_part = asyncio.ensure_future(anext(stream, None))
        try:
            part = await asyncio.shield(next_part)
        finally:
            next_part.cancel()
        if part is None:
            return
        yield part
