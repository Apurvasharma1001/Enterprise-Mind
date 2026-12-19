"""Requests to the demo GitHub organization with the write token of the demo scripts (D-39)."""

import asyncio
from typing import Self

import httpx

from app.config import Settings
from app.github.client import build_http_client
from app.github.rate_limit import (
    RateLimit,
    RateLimitExhausted,
    check_budget,
    is_rate_limited,
    read_rate_limit,
    read_retry_time,
)

DEMO_ORGANIZATION = "technova-demo"
# GitHub asks for at least a second between requests that create or change content; faster
# ones can trip its secondary rate limit, which refuses requests for a minute or more.
WRITE_PAUSE_SECONDS = 1.0


class DemoTokenMissing(Exception):
    """DEMO_GITHUB_TOKEN is not set in .env."""


class DemoGitHub:
    """Sends requests with the demo write token, stopping before the budget runs out."""

    def __init__(
        self,
        token: str,
        transport: httpx.AsyncBaseTransport | None = None,
        write_pause: float = WRITE_PAUSE_SECONDS,
    ) -> None:
        self.http = build_http_client(token, transport)
        self.rate_limit: RateLimit | None = None
        self.write_pause = write_pause

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exception_details: object) -> None:
        await self.http.aclose()

    async def send(self, method: str, url: str, json: object | None = None) -> httpx.Response:
        """Send a request within the rate limit; the caller decides what each status means."""
        check_budget(self.rate_limit)
        if method != "GET":
            await asyncio.sleep(self.write_pause)
        response = await self.http.request(method, url, json=json)
        self.rate_limit = read_rate_limit(response) or self.rate_limit
        if is_rate_limited(response):
            raise RateLimitExhausted(read_retry_time(response))
        return response


def read_demo_token(settings: Settings) -> str:
    if settings.demo_github_token is None:
        raise DemoTokenMissing("Set DEMO_GITHUB_TOKEN in .env to reach the demo organization")
    return settings.demo_github_token.get_secret_value()


def create_demo_github(settings: Settings) -> DemoGitHub:
    return DemoGitHub(read_demo_token(settings))
