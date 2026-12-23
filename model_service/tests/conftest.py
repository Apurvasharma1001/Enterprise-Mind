import pytest


@pytest.fixture
def anyio_backend() -> str:
    # anyio would also run every async test on trio whenever trio is installed.
    return "asyncio"
