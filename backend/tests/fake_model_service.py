"""A stand-in for the model service that makes up a vector for each text without a model."""

import hashlib
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

import httpx


@dataclass
class FakeModelService:
    """Answers /embed as the model service does and keeps the texts it was given."""

    embedded_texts: list[str] = field(default_factory=list)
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
        texts = json.loads(request.content)["texts"]
        self.embedded_texts += texts
        return httpx.Response(200, json={"vectors": [make_vector(text) for text in texts]})


def make_vector(text: str) -> list[float]:
    """Return 768 numbers that are always the same for a text and differ between texts."""
    return [float(byte) for byte in hashlib.sha256(text.encode()).digest()] * 24
