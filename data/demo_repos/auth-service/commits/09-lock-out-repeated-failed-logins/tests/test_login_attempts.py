from fastapi.testclient import TestClient

PASSWORD = "correct horse"


def sign_up_and_fail(client: TestClient, failures: int) -> None:
    client.post("/users", json={"email": "asha@example.com", "password": PASSWORD})
    for _ in range(failures):
        client.post("/login", json={"email": "asha@example.com", "password": "wrong horse"})


def test_fifth_failed_login_locks_the_email(client: TestClient) -> None:
    sign_up_and_fail(client, 5)

    response = client.post("/login", json={"email": "asha@example.com", "password": PASSWORD})

    assert response.status_code == 429
    assert 0 < int(response.headers["Retry-After"]) <= 15 * 60


def test_four_failed_logins_do_not_lock_the_email(client: TestClient) -> None:
    sign_up_and_fail(client, 4)

    response = client.post("/login", json={"email": "asha@example.com", "password": PASSWORD})

    assert response.status_code == 200


def test_successful_login_clears_the_failures(client: TestClient) -> None:
    sign_up_and_fail(client, 4)
    client.post("/login", json={"email": "asha@example.com", "password": PASSWORD})
    for _ in range(4):
        client.post("/login", json={"email": "asha@example.com", "password": "wrong horse"})

    response = client.post("/login", json={"email": "asha@example.com", "password": PASSWORD})

    assert response.status_code == 200


def test_lock_applies_only_to_its_email(client: TestClient) -> None:
    sign_up_and_fail(client, 5)
    client.post("/users", json={"email": "ravi@example.com", "password": PASSWORD})

    response = client.post("/login", json={"email": "ravi@example.com", "password": PASSWORD})

    assert response.status_code == 200
