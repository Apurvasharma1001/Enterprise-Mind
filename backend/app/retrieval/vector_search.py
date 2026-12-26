"""Search the chunks of the repositories that a user may see (SRS 3.5, FR-36, D-56)."""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Any

from qdrant_client import AsyncQdrantClient, models
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.chunker import Chunk, ChunkKind
from app.auth.access_scope import AccessScope, require_scope
from app.db.repositories.projects import list_repositories
from app.knowledge.vector_writer import BM25_MODEL, BM25_VECTOR, CHUNK_COLLECTION, DENSE_VECTOR
from app.retrieval.model_service_client import ModelServiceClient

# How many chunks each of the two searches finds, and how many the reranker gets of both.
CANDIDATES = 30
# The fusion adds up 1 / (60 + place) for each search that found a chunk. With 60, a chunk that
# both searches found comes before every chunk that only one of them found.
FUSION_CONSTANT = 60
# Qdrant returns chunks with equal scores in a different order each time, and without weights the
# chunks at the same place of the two searches have equal scores.
MEANING_WEIGHT = 1.001
WORDS_WEIGHT = 1.0


@dataclass(frozen=True)
class FoundChunk:
    """A chunk that a search found, with the repository and the commit it was read from."""

    repository_name: str
    commit_sha: str
    chunk: Chunk


@dataclass(frozen=True)
class ChunkSearch:
    """Searches the Qdrant collection that the index-worker fills."""

    qdrant: AsyncQdrantClient
    model_service: ModelServiceClient
    collection: str = CHUNK_COLLECTION

    async def find_chunks(
        self,
        session: AsyncSession,
        scope: AccessScope,
        question: str,
        limit: int,
        project_ids: Collection[int] | None = None,
    ) -> list[FoundChunk]:
        """Find the chunks that fit the question best in the repositories in scope, best first.

        With project ids, only the repositories of these projects are searched.
        """
        candidates = await self.find_candidates(session, scope, question, project_ids)
        if not candidates:
            return []
        passages = [candidate.chunk.passage for candidate in candidates]
        scores = await self.model_service.score_passages(question, passages)
        return order_by_both_places(candidates, scores)[:limit]

    async def find_candidates(
        self,
        session: AsyncSession,
        scope: AccessScope,
        question: str,
        project_ids: Collection[int] | None = None,
    ) -> list[FoundChunk]:
        """Search by meaning and by words in the repositories in scope and merge the results."""
        require_scope(scope)
        # Read again for every search, so a repository that was just unlinked is no longer found.
        name_of_id = {
            repository.github_id: f"{repository.owner}/{repository.name}"
            for repository in await list_repositories(session, scope, project_ids)
        }
        if not name_of_id:
            return []
        by_meaning = models.Prefetch(
            query=await self.model_service.embed_query(question),
            using=DENSE_VECTOR,
            limit=CANDIDATES,
        )
        by_words = models.Prefetch(
            query=models.Document(text=question, model=BM25_MODEL),
            using=BM25_VECTOR,
            limit=CANDIDATES,
        )
        fusion = models.Rrf(k=FUSION_CONSTANT, weights=[MEANING_WEIGHT, WORDS_WEIGHT])
        in_scope = models.FieldCondition(
            key="repository_github_id", match=models.MatchAny(any=list(name_of_id))
        )
        result = await self.qdrant.query_points(
            self.collection,
            prefetch=[by_meaning, by_words],
            query=models.RrfQuery(rrf=fusion),
            # Qdrant applies this filter inside both searches, so chunks from outside the scope are
            # never candidates.
            query_filter=models.Filter(must=[in_scope]),
            limit=CANDIDATES,
        )
        return [read_found_chunk(point.payload or {}, name_of_id) for point in result.points]


def read_found_chunk(payload: dict[str, Any], name_of_id: dict[int, str]) -> FoundChunk:
    """Read what the index-worker stored with a chunk."""
    return FoundChunk(
        repository_name=name_of_id[payload["repository_github_id"]],
        commit_sha=payload["commit_sha"],
        chunk=Chunk(
            path=payload["path"],
            language=payload["language"],
            kind=ChunkKind(payload["kind"]),
            start_line=payload["start_line"],
            end_line=payload["end_line"],
            header=payload["header"],
            text=payload["text"],
        ),
    )


def order_by_both_places(candidates: list[FoundChunk], scores: list[float]) -> list[FoundChunk]:
    """Order chunks by their place in the search plus their place by the reranker's scores."""
    # The reranker has a second vote and does not decide alone: on its own it helps questions that
    # name a function, but moves the right chunk of other questions down (D-56).
    places = range(len(candidates))
    best_score_first = sorted(places, key=lambda place: scores[place], reverse=True)
    place_by_score = {place: by_score for by_score, place in enumerate(best_score_first)}
    # Of two equal sums, sorted() keeps the chunk first that the search put first.
    best_first = sorted(places, key=lambda place: place + place_by_score[place])
    return [candidates[place] for place in best_first]
