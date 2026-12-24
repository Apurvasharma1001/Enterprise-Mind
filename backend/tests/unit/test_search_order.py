import pytest

from app.analysis.chunker import Chunk, ChunkKind
from app.retrieval.vector_search import FoundChunk, order_by_both_places


def make_found_chunk(text: str) -> FoundChunk:
    chunk = Chunk("app/login.py", "Python", ChunkKind.CODE, 1, 2, header="", text=text)
    return FoundChunk("technova/shop", "1111111", chunk)


@pytest.mark.parametrize(
    ("scores", "order"),
    [
        ([0.9, 0.5, 0.1], ["first", "second", "third"]),
        ([0.2, 0.2, 0.2], ["first", "second", "third"]),
        ([0.1, 0.9, 0.5], ["second", "first", "third"]),
        ([0.1, 0.5, 0.9], ["first", "second", "third"]),
    ],
    ids=["reranker agrees", "equal scores", "reranker prefers second", "reranker reverses all"],
)
def test_places_in_the_search_and_by_the_scores_count_the_same(
    scores: list[float], order: list[str]
) -> None:
    candidates = [make_found_chunk(text) for text in ("first", "second", "third")]

    ordered = order_by_both_places(candidates, scores)

    assert [found.chunk.text for found in ordered] == order
