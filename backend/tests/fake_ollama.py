"""A stand-in for Ollama that gives prepared replies without a model, and such replies."""

import json
from collections.abc import AsyncIterator

import httpx

from app.agents.state import Statement
from app.llm.ollama_client import OllamaClient


def in_full(question: str) -> str:
    """The reply that completes a question."""
    return json.dumps({"complete_question": question})


def plan(topic: str, project: str | None = None, language: str | None = None) -> str:
    """The reply that plans to look up one topic."""
    fields = {"folder": None, "language": language, "project": project, "search": None}
    return json.dumps(fields | {"topics": [topic]})


def say(sentence: str, *sources: str) -> Statement:
    return Statement(sentence=sentence, sources=list(sources))


def reply(*statements: Statement) -> str:
    """The reply that answers with these statements."""
    return json.dumps([statement.model_dump() for statement in statements])


async def write_lines(pieces: AsyncIterator[str]) -> AsyncIterator[bytes]:
    """The line that Ollama sends for each piece of a reply."""
    async for piece in pieces:
        yield json.dumps({"message": {"content": piece}}).encode() + b"\n"


class FakeOllama:
    """Answers each request with the next of its replies, and keeps what it was asked.

    A reply is a text, or its pieces if it comes slowly or breaks off.
    """

    def __init__(self, *replies: str | AsyncIterator[str]) -> None:
        self.replies = list(replies)
        # The last message of each request, which holds the question.
        self.asked: list[str] = []

    def connect(self) -> OllamaClient:
        return OllamaClient("http://ollama.test", "qwen3:4b", httpx.MockTransport(self.answer))

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.asked.append(json.loads(request.content)["messages"][-1]["content"])
        next_reply = self.replies.pop(0)
        if not isinstance(next_reply, str):
            return httpx.Response(200, content=write_lines(next_reply))
        message = {"role": "assistant", "content": next_reply}
        return httpx.Response(200, json={"message": message, "done_reason": "stop"})
