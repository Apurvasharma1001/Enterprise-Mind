import json

import httpx
import pytest

from app.retrieval.model_service_client import ModelServiceClient, ModelServiceFailed

pytestmark = pytest.mark.anyio

ADDRESS = "http://model-service.test"


async def test_passages_get_their_vectors_in_their_order() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        assert request.url == f"{ADDRESS}/embed"
        asked = json.loads(request.content)
        assert asked["kind"] == "passage"
        return httpx.Response(200, json={"vectors": [[len(text), 0.5] for text in asked["texts"]]})

    async with ModelServiceClient(ADDRESS, httpx.MockTransport(answer)) as model_service:
        vectors = await model_service.embed_passages(["one", "three", ""])

    assert vectors == [[3, 0.5], [5, 0.5], [0, 0.5]]


async def test_question_is_embedded_as_a_query() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        assert request.url == f"{ADDRESS}/embed"
        assert json.loads(request.content) == {"kind": "query", "texts": ["Who logs in?"]}
        return httpx.Response(200, json={"vectors": [[0.25, 0.75]]})

    async with ModelServiceClient(ADDRESS, httpx.MockTransport(answer)) as model_service:
        assert await model_service.embed_query("Who logs in?") == [0.25, 0.75]


async def test_passages_get_their_scores_for_a_question_in_their_order() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        assert request.url == f"{ADDRESS}/rerank"
        asked = json.loads(request.content)
        scores = [float(asked["query"] in passage) for passage in asked["passages"]]
        return httpx.Response(200, json={"scores": scores})

    async with ModelServiceClient(ADDRESS, httpx.MockTransport(answer)) as model_service:
        scores = await model_service.score_passages("login", ["the login page", "a cart"])

    assert scores == [1.0, 0.0]


async def test_service_that_is_not_running_is_named_with_its_address() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("All connection attempts failed")

    async with ModelServiceClient(ADDRESS, httpx.MockTransport(refuse)) as model_service:
        with pytest.raises(ModelServiceFailed, match=rf"{ADDRESS} .*All connection attempts"):
            await model_service.embed_passages(["text"])


async def test_refused_request_fails_with_the_status_of_the_answer() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(422))

    async with ModelServiceClient(ADDRESS, transport) as model_service:
        with pytest.raises(ModelServiceFailed, match="422"):
            await model_service.embed_passages(["text"] * 65)
