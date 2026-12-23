"""Reads of the search index for tests."""

from typing import Any

from app.knowledge.vector_writer import ChunkIndex


async def read_payloads(chunk_index: ChunkIndex) -> list[dict[str, Any]]:
    points, _ = await chunk_index.qdrant.scroll(chunk_index.collection, limit=1000)
    return [point.payload or {} for point in points]


async def read_texts(chunk_index: ChunkIndex) -> list[str]:
    return sorted(payload["text"] for payload in await read_payloads(chunk_index))
