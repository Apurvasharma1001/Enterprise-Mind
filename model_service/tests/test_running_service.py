"""Checks of the real models. They need the container: uv run pytest -m live"""

from math import sumprod

import httpx
import pytest

pytestmark = pytest.mark.live

SERVICE_URL = "http://localhost:8001"

QUERY = "Which function checks the password when somebody signs in?"
ANSWER = "def verify_password(password, stored):\n    return hasher.verify(stored, password)"
OTHER_PASSAGES = [
    "def list_products(page):\n    return database.query(Product).offset(page * 20).limit(20)",
    "The nightly job writes the sales of each region into a CSV file.",
    "class PaymentRefund:\n    order_id: int\n    amount: Decimal",
]


def embed(kind: str, *texts: str) -> list[list[float]]:
    reply = httpx.post(f"{SERVICE_URL}/embed", json={"kind": kind, "texts": texts}, timeout=30)
    vectors: list[list[float]] = reply.raise_for_status().json()["vectors"]
    return vectors


def test_a_vector_has_768_numbers_and_length_one() -> None:
    [vector] = embed("passage", ANSWER)

    assert len(vector) == 768
    assert sumprod(vector, vector) == pytest.approx(1, abs=0.01)


def test_the_passage_that_answers_a_query_is_nearest_to_it() -> None:
    [query] = embed("query", QUERY)
    [answer, *others] = embed("passage", ANSWER, *OTHER_PASSAGES)

    assert sumprod(query, answer) > max(sumprod(query, other) for other in others)


def test_the_passage_that_answers_a_query_scores_highest() -> None:
    passages = [*OTHER_PASSAGES, ANSWER]
    reply = httpx.post(
        f"{SERVICE_URL}/rerank", json={"query": QUERY, "passages": passages}, timeout=30
    )
    scores = reply.raise_for_status().json()["scores"]

    assert scores.index(max(scores)) == passages.index(ANSWER)
    assert all(0 <= score <= 1 for score in scores)


def test_a_query_is_embedded_with_the_instruction_of_the_model_card() -> None:
    [query] = embed("query", QUERY)
    instruction = "Represent this sentence for searching relevant passages: "
    [with_instruction, without_instruction] = embed("passage", instruction + QUERY, QUERY)

    assert sumprod(query, with_instruction) == pytest.approx(1, abs=0.01)
    assert sumprod(query, without_instruction) < 0.98


def test_a_vector_does_not_depend_on_the_other_texts_of_the_request() -> None:
    [alone] = embed("passage", ANSWER)
    [together, *_] = embed("passage", ANSWER, *OTHER_PASSAGES, "a much longer text " * 100)

    assert sumprod(alone, together) == pytest.approx(1, abs=0.01)


def test_only_the_first_512_tokens_of_a_text_count() -> None:
    beginning = "payment " * 600
    [vector, same_beginning] = embed("passage", beginning, beginning + "password " * 200)

    assert sumprod(vector, same_beginning) == pytest.approx(1, abs=0.01)
