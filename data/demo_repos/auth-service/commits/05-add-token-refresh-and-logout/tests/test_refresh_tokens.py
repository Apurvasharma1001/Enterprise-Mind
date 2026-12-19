from fakeredis import FakeRedis
from fastapi.testclient import TestClient

PASSWORD = "correct horse"


def log_in(client: TestClient) -> dict[str, str]:
    client.post("/users", json={"email": "asha@example.com", "password": PASSWORD})
    response = client.post("/login", json={"email": "asha@example.com", "password": PASSWORD})
    return response.json()


def test_refresh_returns_new_tokens_and_ends_the_old_refresh_token(client: TestClient) -> None:
    tokens = log_in(client)

    refreshed = client.post("/token/refresh", json={"refresh_token": tokens["refresh_token"]})
    reused = client.post("/token/refresh", json={"refresh_token": tokens["refresh_token"]})

    assert refreshed.status_code == 200
    assert refreshed.json()["refresh_token"] != tokens["refresh_token"]
    assert reused.status_code == 401


def test_logout_ends_the_refresh_token(client: TestClient) -> None:
    tokens = log_in(client)

    logout = client.post("/logout", json={"refresh_token": tokens["refresh_token"]})
    refreshed = client.post("/token/refresh", json={"refresh_token": tokens["refresh_token"]})

    assert logout.status_code == 204
    assert refreshed.status_code == 401


def test_redis_keeps_only_a_hash_of_the_refresh_token(client: TestClient, redis: FakeRedis) -> None:
    tokens = log_in(client)

    keys = redis.keys("refresh-token:*")

    assert len(keys) == 1
    assert tokens["refresh_token"] not in keys[0]
