from collections.abc import Iterator

import mongomock
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.mongo import get_database


@pytest.fixture
def client() -> Iterator[TestClient]:
    database = mongomock.MongoClient()["payments"]
    app.dependency_overrides[get_database] = lambda: database
    yield TestClient(app)
    app.dependency_overrides.clear()
