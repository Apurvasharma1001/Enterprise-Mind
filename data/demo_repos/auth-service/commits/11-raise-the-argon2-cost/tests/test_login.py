from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.models import User

PASSWORD = "correct horse"


def sign_up(client: TestClient) -> None:
    client.post("/users", json={"email": "asha@example.com", "password": PASSWORD})


def test_login_returns_tokens_for_the_user(client: TestClient) -> None:
    sign_up(client)

    response = client.post("/login", json={"email": "asha@example.com", "password": PASSWORD})
    tokens = response.json()
    me = client.get("/users/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})

    assert response.status_code == 200
    assert set(tokens) == {"access_token", "refresh_token", "token_type"}
    assert me.json() == {"id": 1, "email": "asha@example.com"}


def test_login_refuses_a_wrong_password(client: TestClient) -> None:
    sign_up(client)

    response = client.post("/login", json={"email": "asha@example.com", "password": "wrong horse"})

    assert response.status_code == 401


def test_login_refuses_an_unknown_email(client: TestClient) -> None:
    response = client.post("/login", json={"email": "nobody@example.com", "password": PASSWORD})

    assert response.status_code == 401


def test_token_signed_with_another_secret_is_refused(client: TestClient) -> None:
    sign_up(client)
    expiry = datetime.now(UTC) + timedelta(minutes=5)
    forged = jwt.encode(
        {"sub": "1", "exp": expiry}, "another-secret-that-is-at-least-32-bytes", algorithm="HS256"
    )

    response = client.get("/users/me", headers={"Authorization": f"Bearer {forged}"})

    assert response.status_code == 401


def test_login_upgrades_a_hash_from_v1_0(client: TestClient, engine: Engine) -> None:
    v1_0_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
    with Session(engine) as session:
        session.add(User(email="asha@example.com", password_hash=v1_0_hasher.hash(PASSWORD)))
        session.commit()

    response = client.post("/login", json={"email": "asha@example.com", "password": PASSWORD})

    with Session(engine) as session:
        password_hash = session.scalars(select(User.password_hash)).one()
    assert response.status_code == 200
    assert "$m=65536,t=3,p=4$" in password_hash
