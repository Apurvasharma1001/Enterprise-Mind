from fastapi.testclient import TestClient


def test_sign_up_returns_the_user_with_a_lower_case_email(client: TestClient) -> None:
    response = client.post(
        "/users", json={"email": "Asha.Menon@Example.com", "password": "correct horse"}
    )

    assert response.status_code == 201
    assert response.json() == {"id": 1, "email": "asha.menon@example.com"}


def test_sign_up_refuses_an_email_that_is_taken(client: TestClient) -> None:
    client.post("/users", json={"email": "asha@example.com", "password": "correct horse"})

    response = client.post("/users", json={"email": "ASHA@example.com", "password": "another one"})

    assert response.status_code == 409


def test_sign_up_refuses_a_short_password(client: TestClient) -> None:
    response = client.post("/users", json={"email": "asha@example.com", "password": "short"})

    assert response.status_code == 422
