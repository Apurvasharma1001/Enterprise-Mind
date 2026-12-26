"""A stand-in for Ollama that gives prepared replies without a model."""

import json

import httpx

from app.llm.ollama_client import OllamaClient


class FakeOllama:
    """Answers each request with the next of its replies, and keeps what it was asked."""

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        # The last message of each request, which holds the question.
        self.asked: list[str] = []

    def connect(self) -> OllamaClient:
        return OllamaClient("http://ollama.test", "qwen3:4b", httpx.MockTransport(self.answer))

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.asked.append(json.loads(request.content)["messages"][-1]["content"])
        message = {"role": "assistant", "content": self.replies.pop(0)}
        return httpx.Response(200, json={"message": message, "done_reason": "stop"})
