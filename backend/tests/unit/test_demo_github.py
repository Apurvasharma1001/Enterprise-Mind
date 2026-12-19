import time

import httpx
import pytest

from scripts.demo_github import DemoGitHub

pytestmark = pytest.mark.anyio


def answer_success(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={})


async def time_two_requests(method: str, write_pause: float) -> float:
    transport = httpx.MockTransport(answer_success)
    async with DemoGitHub("test-token", transport=transport, write_pause=write_pause) as github:
        started = time.monotonic()
        await github.send(method, "/repos/technova-demo/tiny-service/issues")
        await github.send(method, "/repos/technova-demo/tiny-service/issues")
        return time.monotonic() - started


async def test_each_write_waits_for_the_pause_first() -> None:
    assert await time_two_requests("POST", write_pause=0.05) >= 0.09


async def test_reads_do_not_wait() -> None:
    # Two reads that waited would take ten seconds.
    assert await time_two_requests("GET", write_pause=5) < 1
