"""Client of the model service: vectors for texts and scores for passages (SRS 8.2, D-53)."""

from typing import Self

import httpx
from pydantic import BaseModel

# The model service refuses more texts in one request.
MAX_TEXTS_PER_REQUEST = 64
# On the GPU a request takes less than a second; on the processor it can take many, and a request
# waits until the models are done with the ones before it.
REQUEST_TIMEOUT_SECONDS = 60


class ModelServiceFailed(Exception):
    """The model service could not be reached or refused the request."""


class EmbedReply(BaseModel):
    vectors: list[list[float]]


class RerankReply(BaseModel):
    scores: list[float]


class ModelServiceClient:
    """Asks the model service for the vectors of texts and for the scores of passages."""

    def __init__(self, base_url: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.http = httpx.AsyncClient(
            base_url=base_url, timeout=REQUEST_TIMEOUT_SECONDS, transport=transport
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exception_details: object) -> None:
        await self.http.aclose()

    async def embed_passages(self, passages: list[str]) -> list[list[float]]:
        """Return the vector of each passage in their order, for up to MAX_TEXTS_PER_REQUEST."""
        reply = await self.post("/embed", {"kind": "passage", "texts": passages})
        return EmbedReply.model_validate_json(reply).vectors

    async def embed_query(self, question: str) -> list[float]:
        """Return the vector of a question, for comparing it with the vectors of passages."""
        reply = await self.post("/embed", {"kind": "query", "texts": [question]})
        return EmbedReply.model_validate_json(reply).vectors[0]

    async def score_passages(self, question: str, passages: list[str]) -> list[float]:
        """Score from 0 to 1 how well each passage answers the question, in the passages' order."""
        reply = await self.post("/rerank", {"query": question, "passages": passages})
        return RerankReply.model_validate_json(reply).scores

    async def post(self, path: str, body: dict[str, object]) -> bytes:
        try:
            response = await self.http.post(path, json=body)
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise ModelServiceFailed(
                f"the model service at {self.http.base_url} failed at {path}: {error!r}"
            ) from error
        return response.content
