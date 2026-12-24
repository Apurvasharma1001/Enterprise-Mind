"""A stand-in for the model service that makes up vectors and scores without a model."""

import hashlib
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

import httpx


@dataclass
class FakeModelService:
    """Answers /embed and /rerank as the model service does and keeps the texts it was given."""

    embedded_texts: list[str] = field(default_factory=list)
    embedded_questions: list[str] = field(default_factory=list)
    scored_passages: list[str] = field(default_factory=list)
    # This passage gets a higher score than all others, whose scores are equal.
    favored_passage: str | None = None
    # The number of requests it answers before it stops working; None if it never stops.
    requests_until_failure: int | None = None
    # Runs before each answer, for something that happens while a worker waits for vectors.
    before_answer: Callable[[], Awaitable[None]] | None = None

    async def answer(self, request: httpx.Request) -> httpx.Response:
        if self.before_answer is not None:
            await self.before_answer()
        if self.requests_until_failure is not None:
            if self.requests_until_failure == 0:
                return httpx.Response(503)
            self.requests_until_failure -= 1
        asked = json.loads(request.content)
        if request.url.path == "/rerank":
            return self.answer_rerank(asked["passages"])
        kept = self.embedded_questions if asked["kind"] == "query" else self.embedded_texts
        kept.extend(asked["texts"])
        return httpx.Response(200, json={"vectors": [make_vector(text) for text in asked["texts"]]})

    def answer_rerank(self, passages: list[str]) -> httpx.Response:
        if not passages:
            return httpx.Response(422)
        self.scored_passages += passages
        scores = [float(passage == self.favored_passage) for passage in passages]
        return httpx.Response(200, json={"scores": scores})


def make_vector(text: str) -> list[float]:
    """Return 768 numbers that are always the same for a text and differ between texts."""
    return [float(byte) for byte in hashlib.sha256(text.encode()).digest()] * 24
