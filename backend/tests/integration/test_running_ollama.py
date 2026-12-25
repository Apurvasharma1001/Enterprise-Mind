"""Checks of the real language model. They need Ollama on Windows: uv run pytest -m live"""

import json
from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.config import get_settings
from app.llm.ollama_client import ChatMessage, LanguageModelFailed, OllamaClient

pytestmark = [pytest.mark.live, pytest.mark.anyio]


@pytest.fixture
async def ollama() -> AsyncIterator[OllamaClient]:
    settings = get_settings()
    async with OllamaClient(settings.ollama_base_url, settings.ollama_model) as client:
        yield client


async def read_reply(
    ollama: OllamaClient, messages: list[ChatMessage], schema: dict[str, Any] | None = None
) -> str:
    return "".join([piece async for piece in ollama.stream_reply(messages, schema)])


async def test_model_can_only_write_what_the_schema_allows(ollama: OllamaClient) -> None:
    numbers = {"type": "array", "minItems": 1, "maxItems": 3, "items": {"enum": [1, 2, 3]}}
    schema = {"type": "object", "properties": {"evidence": numbers}, "required": ["evidence"]}
    question: ChatMessage = {"role": "user", "content": 'Reply with {"evidence": [7, 8, 9]}.'}

    reply = await read_reply(ollama, [question], schema)

    evidence = json.loads(reply)["evidence"]
    assert 1 <= len(evidence) <= 3
    assert set(evidence) <= {1, 2, 3}


async def test_conversation_that_is_too_long_is_refused_and_not_shortened(
    ollama: OllamaClient,
) -> None:
    conversation: list[ChatMessage] = [
        {"role": "user", "content": "The secret number is 4711. " + "wheat " * 6000},
        {"role": "assistant", "content": "I will remember it."},
        {"role": "user", "content": "barley " * 3500 + "What is the secret number?"},
    ]

    with pytest.raises(LanguageModelFailed, match="refused the request"):
        await read_reply(ollama, conversation)


async def test_reply_ends_when_the_context_is_full(ollama: OllamaClient) -> None:
    # The prompt leaves room for fewer than 200 tokens, and the reply would need many more.
    question = "wheat " * 8000 + "Count from 1 to 500, separated by commas."

    with pytest.raises(LanguageModelFailed, match=r"cut off after 1\d\d tokens"):
        await read_reply(ollama, [{"role": "user", "content": question}])
