from dataclasses import replace

import pytest
from qdrant_client import models

from app.analysis.chunker import Chunk, ChunkKind
from app.knowledge import vector_writer
from app.knowledge.vector_writer import (
    BM25_MODEL,
    BM25_VECTOR,
    DENSE_VECTOR,
    ChunkIndex,
    IndexChanges,
)
from app.retrieval.model_service_client import ModelServiceFailed
from tests.fake_model_service import FakeModelService, make_vector
from tests.index_reads import read_payloads, read_texts

pytestmark = pytest.mark.anyio

# The ids that GitHub gives two repositories.
SHOP = 101
WEBSITE = 102
FIRST_SHA = "1111111111111111111111111111111111111111"
SECOND_SHA = "2222222222222222222222222222222222222222"

CART = Chunk(
    path="shop/cart.py",
    language="Python",
    kind=ChunkKind.CODE,
    start_line=3,
    end_line=4,
    header="technova-demo/shop shop/cart.py\nadd",
    text="def add(cart, item):\n    cart.append(item)",
)
README = Chunk(
    path="README.md",
    language="Markdown",
    kind=ChunkKind.README,
    start_line=1,
    end_line=1,
    header="technova-demo/shop README.md\nShop",
    text="# Shop",
)


def make_chunks(count: int) -> list[Chunk]:
    return [replace(CART, start_line=number, text=f"item_{number} = 1") for number in range(count)]


async def search_texts(
    chunk_index: ChunkIndex, vector_name: str, query: list[float] | models.Document
) -> list[str]:
    """The texts of the chunks that a search finds, best first."""
    result = await chunk_index.qdrant.query_points(
        chunk_index.collection, query=query, using=vector_name
    )
    return [(point.payload or {})["text"] for point in result.points]


async def test_new_chunk_is_stored_with_its_repository_commit_and_place(
    chunk_index: ChunkIndex, model_service: FakeModelService
) -> None:
    changes = await chunk_index.replace_chunks(SHOP, FIRST_SHA, [CART])

    assert changes == IndexChanges(added=1, deleted=0)
    assert await read_payloads(chunk_index) == [
        {
            "repository_github_id": SHOP,
            "commit_sha": FIRST_SHA,
            "path": "shop/cart.py",
            "language": "Python",
            "kind": "code",
            "start_line": 3,
            "end_line": 4,
            "header": "technova-demo/shop shop/cart.py\nadd",
            "text": "def add(cart, item):\n    cart.append(item)",
        }
    ]
    assert model_service.embedded_texts == [f"{CART.header}\n{CART.text}"]


async def test_unchanged_chunks_are_not_embedded_again_and_keep_their_commit(
    chunk_index: ChunkIndex, model_service: FakeModelService
) -> None:
    await chunk_index.replace_chunks(SHOP, FIRST_SHA, [CART, README])
    model_service.embedded_texts.clear()

    changes = await chunk_index.replace_chunks(SHOP, SECOND_SHA, [CART, README])

    assert changes == IndexChanges(added=0, deleted=0)
    assert model_service.embedded_texts == []
    commits = {payload["commit_sha"] for payload in await read_payloads(chunk_index)}
    assert commits == {FIRST_SHA}


@pytest.mark.parametrize(
    "changed_cart",
    [
        replace(CART, text="def add(cart, item):\n    cart.insert(0, item)"),
        replace(CART, start_line=13, end_line=14),
        replace(CART, header="technova-demo/store shop/cart.py\nadd"),
    ],
    ids=["new text", "same text further down", "repository renamed"],
)
async def test_changed_chunk_takes_the_place_of_the_old_one_and_the_others_stay(
    chunk_index: ChunkIndex, model_service: FakeModelService, changed_cart: Chunk
) -> None:
    await chunk_index.replace_chunks(SHOP, FIRST_SHA, [CART, README])
    model_service.embedded_texts.clear()

    changes = await chunk_index.replace_chunks(SHOP, SECOND_SHA, [changed_cart, README])

    assert changes == IndexChanges(added=1, deleted=1)
    assert model_service.embedded_texts == [f"{changed_cart.header}\n{changed_cart.text}"]
    held = {payload["path"]: payload for payload in await read_payloads(chunk_index)}
    assert held["README.md"]["commit_sha"] == FIRST_SHA
    cart = held["shop/cart.py"]
    assert (cart["commit_sha"], cart["start_line"], cart["header"], cart["text"]) == (
        SECOND_SHA,
        changed_cart.start_line,
        changed_cart.header,
        changed_cart.text,
    )


async def test_other_repositories_keep_their_chunks(chunk_index: ChunkIndex) -> None:
    # The same file in two repositories, such as a copied README, is held once for each.
    await chunk_index.replace_chunks(SHOP, FIRST_SHA, [README])
    await chunk_index.replace_chunks(WEBSITE, FIRST_SHA, [README])

    changes = await chunk_index.replace_chunks(SHOP, SECOND_SHA, [])

    assert changes == IndexChanges(added=0, deleted=1)
    assert await chunk_index.count_chunks(SHOP) == 0
    assert await chunk_index.count_chunks(WEBSITE) == 1


async def test_update_that_stopped_halfway_goes_on_where_it_stopped(
    chunk_index: ChunkIndex, model_service: FakeModelService
) -> None:
    await chunk_index.replace_chunks(SHOP, FIRST_SHA, [README])
    # The first request holds 64 texts, and the second one fails.
    model_service.requests_until_failure = 1

    with pytest.raises(ModelServiceFailed, match="503"):
        await chunk_index.replace_chunks(SHOP, SECOND_SHA, make_chunks(100))

    # The old text can still be found, because it goes last.
    assert "# Shop" in await read_texts(chunk_index)
    model_service.requests_until_failure = None
    changes = await chunk_index.replace_chunks(SHOP, SECOND_SHA, make_chunks(100))
    assert changes == IndexChanges(added=36, deleted=1)
    assert await chunk_index.count_chunks(SHOP) == 100


async def test_chunks_beyond_the_first_page_of_ids_are_found_again(
    chunk_index: ChunkIndex, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(vector_writer, "ID_PAGE_SIZE", 2)
    await chunk_index.replace_chunks(SHOP, FIRST_SHA, make_chunks(5))

    changes = await chunk_index.replace_chunks(SHOP, SECOND_SHA, make_chunks(5))

    assert changes == IndexChanges(added=0, deleted=0)


async def test_new_index_version_embeds_every_chunk_again(
    chunk_index: ChunkIndex, monkeypatch: pytest.MonkeyPatch
) -> None:
    await chunk_index.replace_chunks(SHOP, FIRST_SHA, [CART, README])
    monkeypatch.setattr(vector_writer, "INDEX_VERSION", vector_writer.INDEX_VERSION + 1)

    changes = await chunk_index.replace_chunks(SHOP, FIRST_SHA, [CART, README])

    assert changes == IndexChanges(added=2, deleted=2)


async def test_each_chunk_has_the_vector_of_its_own_text(chunk_index: ChunkIndex) -> None:
    chunks = make_chunks(70)
    await chunk_index.replace_chunks(SHOP, FIRST_SHA, chunks)

    # One chunk of the first request to the model service and one of the second.
    for chunk in (chunks[5], chunks[68]):
        vector = make_vector(f"{chunk.header}\n{chunk.text}")
        assert (await search_texts(chunk_index, DENSE_VECTOR, vector))[0] == chunk.text


@pytest.mark.parametrize(
    "question",
    ["payment", "capturePayment", "Captured payments", "charge.ts", "ORDER_TOTAL", "total"],
)
async def test_chunk_is_found_by_the_words_of_its_text_and_its_header(
    chunk_index: ChunkIndex, question: str
) -> None:
    charge = replace(
        CART,
        path="src/charge.ts",
        header="technova-demo/shop src/charge.ts\ncapturePayment",
        text="export const capturePayment = (order_total) => {}",
    )
    await chunk_index.replace_chunks(SHOP, FIRST_SHA, [CART, README, charge])

    query = models.Document(text=question, model=BM25_MODEL)

    assert await search_texts(chunk_index, BM25_VECTOR, query) == [charge.text]


async def test_rare_word_counts_more_than_a_common_one(chunk_index: ChunkIndex) -> None:
    texts = ["cart cart cart", "cart cart cart again", "refund"]
    chunks = [replace(CART, header="", text=text) for text in texts]
    await chunk_index.replace_chunks(SHOP, FIRST_SHA, chunks)

    query = models.Document(text="cart refund", model=BM25_MODEL)

    assert (await search_texts(chunk_index, BM25_VECTOR, query))[0] == "refund"


async def test_creating_the_index_again_keeps_its_chunks(chunk_index: ChunkIndex) -> None:
    await chunk_index.replace_chunks(SHOP, FIRST_SHA, [CART])

    await chunk_index.create_if_missing()

    assert await chunk_index.count_chunks(SHOP) == 1
    collection = await chunk_index.qdrant.get_collection(chunk_index.collection)
    assert set(collection.payload_schema) == {"repository_github_id", "kind", "language"}
