from threading import Lock

import torch
from sentence_transformers import CrossEncoder, SentenceTransformer

from app.api import TextKind

# The Dockerfile puts the models here.
EMBEDDING_MODEL_FOLDER = "/models/bge-base-en-v1.5"
RERANKING_MODEL_FOLDER = "/models/bge-reranker-base"

# The model card asks for this sentence before a search query, and for nothing before a passage.
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "

# The most tokens either model reads; the rest of a longer text is ignored.
MAX_TOKENS = 512


class BgeModels:
    """The embedding model and the reranker (SRS D-10), used by one request at a time."""

    def __init__(self, device: str) -> None:
        # Numbers of two bytes instead of four halve the memory; each device has its own fast kind.
        model_options = {"dtype": torch.float16 if device == "cuda" else torch.bfloat16}
        self.device = device
        self.embedding_model = SentenceTransformer(
            EMBEDDING_MODEL_FOLDER, device=device, model_kwargs=model_options
        )
        self.reranking_model = CrossEncoder(
            RERANKING_MODEL_FOLDER, device=device, max_length=MAX_TOKENS, model_kwargs=model_options
        )
        # Two requests at the same time would need the GPU memory of both.
        self.in_use = Lock()
        # The first use of the GPU loads and may compile code for it, which takes seconds. Doing it
        # here keeps the first question from waiting for that.
        self.embed("query", ["warm-up"])
        self.rerank("warm-up", ["warm-up"])

    def embed(self, kind: TextKind, texts: list[str]) -> list[list[float]]:
        instruction = QUERY_INSTRUCTION if kind == "query" else None
        with self.in_use:
            vectors = self.embedding_model.encode(
                texts, prompt=instruction, normalize_embeddings=True
            )
        return vectors.tolist()

    def rerank(self, query: str, passages: list[str]) -> list[float]:
        with self.in_use:
            scores = self.reranking_model.predict([(query, passage) for passage in passages])
        return scores.tolist()
