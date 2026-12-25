import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import Any

import httpx
import pytest

from app.llm.ollama_client import ChatMessage, LanguageModelFailed, OllamaClient

pytestmark = pytest.mark.anyio

ADDRESS = "http://ollama.test"
MODEL = "qwen3:4b"
QUESTION: list[ChatMessage] = [{"role": "user", "content": "Who works on the Payment Service?"}]
SCHEMA = {"type": "object", "properties": {"topic": {"type": "string"}}}


def write_line(text: str, done_reason: str | None = None) -> bytes:
    """Write a line of a reply as Ollama does; only the last one says why the reply ended."""
    line: dict[str, Any] = {"message": {"role": "assistant", "content": text}, "done": False}
    if done_reason:
        line |= {"done": True, "done_reason": done_reason, "eval_count": 700}
    return json.dumps(line).encode() + b"\n"


def reply_with(*lines: bytes) -> httpx.MockTransport:
    return httpx.MockTransport(lambda request: httpx.Response(200, content=b"".join(lines)))


async def read_reply(
    transport: httpx.AsyncBaseTransport, schema: dict[str, Any] | None = None
) -> str:
    async with OllamaClient(ADDRESS, MODEL, transport) as ollama:
        return await ollama.write_reply(QUESTION, schema)


async def test_pieces_arrive_while_the_model_is_still_writing() -> None:
    first_piece_arrived = asyncio.Event()

    async def write_reply() -> AsyncIterator[bytes]:
        yield write_line("Vikram")
        await first_piece_arrived.wait()
        yield write_line(" and Priya")
        yield write_line("", "stop")

    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=write_reply()))
    pieces = []
    async with OllamaClient(ADDRESS, MODEL, transport) as ollama, asyncio.timeout(5):
        async for piece in ollama.stream_reply(QUESTION):
            pieces.append(piece)
            first_piece_arrived.set()

    assert pieces == ["Vikram", " and Priya", ""]


async def test_whole_reply_joins_the_pieces() -> None:
    transport = reply_with(write_line("Vikram"), write_line(" and Priya"), write_line("", "stop"))

    assert await read_reply(transport) == "Vikram and Priya"


async def test_request_names_the_model_and_the_form_of_the_reply() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        assert request.url == f"{ADDRESS}/api/chat"
        asked = json.loads(request.content)
        assert asked["model"] == MODEL
        assert asked["messages"] == QUESTION
        assert asked["format"] == SCHEMA
        return httpx.Response(200, content=write_line('{"topic": "people"}', "stop"))

    assert await read_reply(httpx.MockTransport(answer), SCHEMA) == '{"topic": "people"}'


async def test_context_and_reply_stay_within_the_memory_of_the_gpu() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        options = json.loads(request.content)["options"]
        assert options["num_ctx"] == 8192
        assert 0 < options["num_predict"] < options["num_ctx"]
        return httpx.Response(200, content=write_line("Vikram", "stop"))

    assert await read_reply(httpx.MockTransport(answer)) == "Vikram"


async def test_ollama_may_not_shorten_a_long_conversation() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        asked = json.loads(request.content)
        assert asked["truncate"] is False
        assert asked["shift"] is False
        return httpx.Response(200, content=write_line("Vikram", "stop"))

    assert await read_reply(httpx.MockTransport(answer)) == "Vikram"


async def test_leaving_a_reply_early_ends_the_request() -> None:
    class EndlessReply(httpx.AsyncByteStream):
        is_closed = False

        async def __aiter__(self) -> AsyncIterator[bytes]:
            while True:
                yield write_line("and ")

        async def aclose(self) -> None:
            self.is_closed = True

    reply = EndlessReply()
    transport = httpx.MockTransport(lambda request: httpx.Response(200, stream=reply))
    async with (
        OllamaClient(ADDRESS, MODEL, transport) as ollama,
        aclosing(ollama.stream_reply(QUESTION)) as pieces,
    ):
        assert await anext(pieces) == "and "
        assert not reply.is_closed

    assert reply.is_closed


async def test_reply_that_was_cut_off_fails() -> None:
    transport = reply_with(write_line('{"topic": "peo'), write_line("", "length"))

    with pytest.raises(LanguageModelFailed, match="cut off after 700 tokens"):
        await read_reply(transport)


async def test_error_in_the_middle_of_a_reply_fails_with_its_reason() -> None:
    transport = reply_with(write_line("Vikram"), b'{"error": "out of memory"}\n')

    with pytest.raises(LanguageModelFailed, match="out of memory"):
        await read_reply(transport)


async def test_connection_that_breaks_in_the_middle_of_a_reply_fails() -> None:
    async def write_reply() -> AsyncIterator[bytes]:
        yield write_line("Vikram")
        raise httpx.RemoteProtocolError("peer closed connection")

    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=write_reply()))

    with pytest.raises(LanguageModelFailed, match="peer closed connection"):
        await read_reply(transport)


async def test_ollama_that_is_not_running_is_named_with_its_address() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("All connection attempts failed")

    with pytest.raises(LanguageModelFailed, match=rf"{ADDRESS} .*All connection attempts"):
        await read_reply(httpx.MockTransport(refuse))


async def test_refused_request_fails_with_the_reason_that_ollama_gives() -> None:
    transport = httpx.MockTransport(
        lambda request: httpx.Response(404, json={"error": f"model '{MODEL}' not found"})
    )

    with pytest.raises(LanguageModelFailed, match=f"refused .*model '{MODEL}' not found"):
        await read_reply(transport)
