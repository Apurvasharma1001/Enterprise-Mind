from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.api import MAX_TEXTS_PER_REQUEST, TextKind, create_app

pytestmark = pytest.mark.anyio


class LengthModels:
    """Stands in for the bge models; its numbers show which text they belong to."""

    device = "cpu"

    def embed(self, kind: TextKind, texts: list[str]) -> list[list[float]]:
        return [[len(text)] for text in texts]

    def rerank(self, query: str, passages: list[str]) -> list[float]:
        return [1 / len(passage) for passage in passages]


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=create_app(LengthModels()))
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def test_health_names_the_device_in_use(client: AsyncClient) -> None:
    reply = await client.get("/health")

    assert reply.json() == {"status": "ok", "device": "cpu"}


async def test_embed_returns_one_vector_per_text_in_order(client: AsyncClient) -> None:
    reply = await client.post("/embed", json={"kind": "passage", "texts": ["four", "eleven", "a"]})

    assert reply.json() == {"vectors": [[4], [6], [1]]}


async def test_embed_refuses_an_unknown_kind_of_text(client: AsyncClient) -> None:
    reply = await client.post("/embed", json={"kind": "question", "texts": ["four"]})

    assert reply.status_code == 422


async def test_rerank_returns_one_score_per_passage_in_order(client: AsyncClient) -> None:
    reply = await client.post("/rerank", json={"query": "which?", "passages": ["four", "a", "to"]})

    assert reply.json() == {"scores": [0.25, 1, 0.5]}


@pytest.mark.parametrize(
    ("path", "fields", "texts_field"),
    [("/embed", {"kind": "passage"}, "texts"), ("/rerank", {"query": "which?"}, "passages")],
)
async def test_a_request_holds_one_to_64_texts(
    client: AsyncClient, path: str, fields: dict[str, str], texts_field: str
) -> None:
    async def ask(text_count: int) -> int:
        reply = await client.post(path, json=fields | {texts_field: ["text"] * text_count})
        return reply.status_code

    assert MAX_TEXTS_PER_REQUEST == 64
    assert [await ask(1), await ask(64)] == [200, 200]
    assert [await ask(0), await ask(65)] == [422, 422]
