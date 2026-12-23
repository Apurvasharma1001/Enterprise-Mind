"""Client of the model service, which turns texts into vectors (SRS 8.2, D-53)."""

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


class ModelServiceClient:
    """Asks the model service for the vectors of texts."""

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
        try:
            response = await self.http.post("/embed", json={"kind": "passage", "texts": passages})
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise ModelServiceFailed(
                f"the model service at {self.http.base_url} gave no vectors: {error!r}"
            ) from error
        return EmbedReply.model_validate_json(response.content).vectors
