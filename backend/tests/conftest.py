import pytest


@pytest.fixture
def anyio_backend() -> str:
    # The app runs on asyncio (uvicorn, asyncpg), so async tests do too. Without this fixture,
    # anyio would also run every async test on trio whenever trio is installed.
    return "asyncio"
