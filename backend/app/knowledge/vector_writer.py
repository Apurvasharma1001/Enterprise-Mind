"""Keep the chunks of each repository in Qdrant the same as its files (SRS 6.3, FR-19, D-55)."""

import json
import re
from dataclasses import asdict, dataclass
from itertools import batched
from uuid import NAMESPACE_OID, uuid5

from qdrant_client import AsyncQdrantClient, models

from app.analysis.chunker import Chunk
from app.retrieval.model_service_client import MAX_TEXTS_PER_REQUEST, ModelServiceClient

CHUNK_COLLECTION = "chunks"
DENSE_VECTOR = "dense"
DENSE_VECTOR_SIZE = 768
BM25_VECTOR = "bm25"
# With this model Qdrant itself splits a text into words and counts them.
BM25_MODEL = "qdrant/bm25"
# Raise this when the vectors of an unchanged chunk would come out different, such as with another
# embedding model. Every chunk then has a new id, so the next sync embeds it again.
INDEX_VERSION = 1
ID_PAGE_SIZE = 1000
NAME = re.compile(r"\w+")
# The places inside capturePayment and HTTPServer where a new word starts.
INNER_WORD_START = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


@dataclass(frozen=True)
class IndexChanges:
    added: int
    deleted: int


@dataclass(frozen=True)
class ChunkIndex:
    """The Qdrant collection with the chunks of all repositories and their vectors.

    The index-worker uses it for the whole system rather than for one user, so its functions take
    no access scope. They read only ids and counts, never the text of a chunk.
    """

    qdrant: AsyncQdrantClient
    model_service: ModelServiceClient
    collection: str = CHUNK_COLLECTION

    async def create_if_missing(self) -> None:
        """Create the collection, and the indexes of the payload fields that searches filter by."""
        if not await self.qdrant.collection_exists(self.collection):
            await self.qdrant.create_collection(
                self.collection,
                # The full vectors stay on disk. Once a segment holds more than 10 MB of them,
                # Qdrant keeps copies with one byte per number in memory and searches compare those.
                vectors_config={
                    DENSE_VECTOR: models.VectorParams(
                        size=DENSE_VECTOR_SIZE, distance=models.Distance.COSINE, on_disk=True
                    )
                },
                quantization_config=models.ScalarQuantization(
                    scalar=models.ScalarQuantizationConfig(
                        type=models.ScalarType.INT8, always_ram=True
                    )
                ),
                # IDF: a word counts more, the fewer chunks hold it.
                sparse_vectors_config={
                    BM25_VECTOR: models.SparseVectorParams(modifier=models.Modifier.IDF)
                },
            )
        # Qdrant leaves an index that exists as it is.
        for field_name, field_type in (
            ("repository_github_id", models.PayloadSchemaType.INTEGER),
            ("kind", models.PayloadSchemaType.KEYWORD),
            ("language", models.PayloadSchemaType.KEYWORD),
        ):
            await self.qdrant.create_payload_index(self.collection, field_name, field_type)

    async def replace_chunks(
        self, repository_github_id: int, commit_sha: str, chunks: list[Chunk]
    ) -> IndexChanges:
        """Make the index hold exactly these chunks of a repository, and embed only the new ones."""
        chunk_of_id = {make_point_id(repository_github_id, chunk): chunk for chunk in chunks}
        held_ids = await self.list_point_ids(repository_github_id)
        new_ids = [point_id for point_id in chunk_of_id if point_id not in held_ids]
        for batch in batched(new_ids, MAX_TEXTS_PER_REQUEST):
            new_chunks = {point_id: chunk_of_id[point_id] for point_id in batch}
            await self.add_chunks(repository_github_id, commit_sha, new_chunks)
        # Deleted last, so that a search in the meantime finds a changed file's old or new text.
        outdated_ids = held_ids - chunk_of_id.keys()
        if outdated_ids:
            selector = models.PointIdsList(points=list(outdated_ids))
            await self.qdrant.delete(self.collection, selector)
        return IndexChanges(added=len(new_ids), deleted=len(outdated_ids))

    async def add_chunks(
        self, repository_github_id: int, commit_sha: str, chunk_of_id: dict[str, Chunk]
    ) -> None:
        texts = [f"{chunk.header}\n{chunk.text}" for chunk in chunk_of_id.values()]
        vectors = await self.model_service.embed_passages(texts)
        points = [
            models.PointStruct(
                id=point_id,
                vector={
                    DENSE_VECTOR: vector,
                    BM25_VECTOR: models.Document(text=add_split_names(text), model=BM25_MODEL),
                },
                payload={
                    "repository_github_id": repository_github_id,
                    "commit_sha": commit_sha,
                    **asdict(chunk),
                },
            )
            for (point_id, chunk), text, vector in zip(
                chunk_of_id.items(), texts, vectors, strict=True
            )
        ]
        await self.qdrant.upsert(self.collection, points)

    async def list_point_ids(self, repository_github_id: int) -> set[str]:
        point_ids: set[str] = set()
        next_page = None
        while True:
            points, next_page = await self.qdrant.scroll(
                self.collection,
                scroll_filter=match_repository(repository_github_id),
                limit=ID_PAGE_SIZE,
                offset=next_page,
                with_payload=False,
            )
            point_ids |= {str(point.id) for point in points}
            if next_page is None:
                return point_ids

    async def count_chunks(self, repository_github_id: int) -> int:
        repository_filter = match_repository(repository_github_id)
        return (await self.qdrant.count(self.collection, repository_filter)).count


def make_point_id(repository_github_id: int, chunk: Chunk) -> str:
    """Make an id from all that a chunk holds, so only an unchanged chunk has its earlier id."""
    content = json.dumps([INDEX_VERSION, repository_github_id, asdict(chunk)], sort_keys=True)
    return str(uuid5(NAMESPACE_OID, content))


def add_split_names(text: str) -> str:
    """Add the words of names such as capturePayment, which Qdrant would take for one word."""
    names = [name for name in NAME.findall(text) if INNER_WORD_START.search(name)]
    return "\n".join([text, *(INNER_WORD_START.sub(" ", name) for name in names)])


def match_repository(repository_github_id: int) -> models.Filter:
    return models.Filter(
        must=[
            models.FieldCondition(
                key="repository_github_id", match=models.MatchValue(value=repository_github_id)
            )
        ]
    )
