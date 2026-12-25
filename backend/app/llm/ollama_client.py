"""Client of Ollama, which runs the language model on the GPU (SRS 8.2, D-59)."""

import json
from collections.abc import AsyncGenerator
from typing import Any, Literal, Self, TypedDict

import httpx

# The prompt and the reply share this many tokens. With twice as many, this model and the two of the
# model service would need more of the GPU's memory than NFR-08 allows (SRS Appendix B).
CONTEXT_TOKENS = 8192
# Plenty for a plan or an answer of a few statements. Without a limit, a model that starts to
# repeat itself would go on until the context is full.
REPLY_TOKENS = 700
# By default Ollama unloads the model after five minutes without a question, and loading it again
# takes most of the three seconds in which an answer should begin (NFR-04).
KEEP_LOADED = "30m"
# How long each piece of a reply may take. The first one includes loading the model, which took
# 37 s when the computer had just started.
PIECE_TIMEOUT_SECONDS = 60


class LanguageModelFailed(Exception):
    """Ollama did not answer, refused the request or could not finish the reply."""


class ChatMessage(TypedDict):
    role: Literal["system", "user", "assistant"]
    content: str


class OllamaClient:
    """Asks the language model for replies."""

    def __init__(
        self, base_url: str, model: str, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self.model = model
        self.http = httpx.AsyncClient(
            base_url=base_url, timeout=PIECE_TIMEOUT_SECONDS, transport=transport
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exception_details: object) -> None:
        await self.http.aclose()

    async def stream_reply(
        self, messages: list[ChatMessage], schema: dict[str, Any] | None = None
    ) -> AsyncGenerator[str, None]:
        """Yield the reply piece by piece while the model writes it.

        With a JSON schema, the reply is JSON of that form. A caller that stops early closes the
        generator, which also makes the model stop writing.
        """
        body = {
            "model": self.model,
            "messages": messages,
            "format": schema,
            "keep_alive": KEEP_LOADED,
            # When the context is full, Ollama would leave out the oldest messages or forget the
            # start of the prompt, and the answer would miss evidence without saying so.
            "truncate": False,
            "shift": False,
            # At temperature 0 the model always takes the likeliest word, so the same question
            # with the same evidence gets the same answer.
            "options": {"num_ctx": CONTEXT_TOKENS, "num_predict": REPLY_TOKENS, "temperature": 0},
        }
        try:
            async with self.http.stream("POST", "/api/chat", json=body) as response:
                if response.is_error:
                    await response.aread()
                    raise LanguageModelFailed(f"Ollama refused the request: {response.text}")
                async for line in response.aiter_lines():
                    yield read_piece(line)
        except httpx.HTTPError as error:
            raise LanguageModelFailed(
                f"the connection to Ollama at {self.http.base_url} failed: {error!r}"
            ) from error

    async def write_reply(
        self, messages: list[ChatMessage], schema: dict[str, Any] | None = None
    ) -> str:
        """Return the whole reply, for callers that cannot use a part of it."""
        return "".join([piece async for piece in self.stream_reply(messages, schema)])


def read_piece(line: str) -> str:
    """Return the text in a line of Ollama's reply, unless the line says that the reply failed."""
    piece = json.loads(line)
    if "error" in piece:
        raise LanguageModelFailed(f"Ollama stopped in the middle of a reply: {piece['error']}")
    if piece.get("done_reason") == "length":
        raise LanguageModelFailed(f"the reply was cut off after {piece['eval_count']} tokens")
    text: str = piece["message"]["content"]
    return text
