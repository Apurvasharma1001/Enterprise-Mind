from typing import Literal, Protocol

from fastapi import FastAPI
from pydantic import BaseModel, Field

# A request keeps the models busy until it is done, so its size decides how long the next one waits.
MAX_TEXTS_PER_REQUEST = 64

TextKind = Literal["query", "passage"]


class TextModels(Protocol):
    device: str

    def embed(self, kind: TextKind, texts: list[str]) -> list[list[float]]: ...

    def rerank(self, query: str, passages: list[str]) -> list[float]: ...


class HealthStatus(BaseModel):
    status: Literal["ok"]
    device: str


class EmbedRequest(BaseModel):
    kind: TextKind
    texts: list[str] = Field(min_length=1, max_length=MAX_TEXTS_PER_REQUEST)


class EmbedReply(BaseModel):
    vectors: list[list[float]]


class RerankRequest(BaseModel):
    query: str
    passages: list[str] = Field(min_length=1, max_length=MAX_TEXTS_PER_REQUEST)


class RerankReply(BaseModel):
    scores: list[float]


def create_app(models: TextModels) -> FastAPI:
    app = FastAPI(title="EnterpriseMind model service")

    # These are plain functions, not async ones, so FastAPI runs each in a thread of its own and
    # /health still answers while the models work.
    @app.get("/health")
    def read_health() -> HealthStatus:
        return HealthStatus(status="ok", device=models.device)

    @app.post("/embed")
    def embed(request: EmbedRequest) -> EmbedReply:
        """Turn each text into a vector, in the order of the texts."""
        return EmbedReply(vectors=models.embed(request.kind, request.texts))

    @app.post("/rerank")
    def rerank(request: RerankRequest) -> RerankReply:
        """Score how well each passage answers the query, from 0 to 1, in the passages' order."""
        return RerankReply(scores=models.rerank(request.query, request.passages))

    return app
