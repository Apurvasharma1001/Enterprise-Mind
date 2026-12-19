import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app import callbacks, payments
from app.schemas import Payment


def create_payment(client: TestClient) -> str:
    payment = {"order_id": "order-3001", "amount": 1500}
    return client.post("/payments", json=payment).json()["id"]


def test_capture_is_tried_again_after_a_database_error(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    payment_id = create_payment(client)
    mark_captured = payments.mark_captured
    attempts: list[str] = []

    def fail_first_attempt(session: Session, payment_id: str) -> Payment:
        attempts.append(payment_id)
        if len(attempts) == 1:
            raise OperationalError("UPDATE payments", {}, ConnectionError("connection lost"))
        return mark_captured(session, payment_id)

    monkeypatch.setattr(payments, "mark_captured", fail_first_attempt)
    monkeypatch.setattr(callbacks, "RETRY_WAIT_SECONDS", 0)
    callback = {"event": "payment.captured", "payment_id": payment_id}
    response = client.post("/provider/callbacks", json=callback)

    assert response.status_code == 204
    assert len(attempts) == 2
    assert client.get(f"/payments/{payment_id}").json()["status"] == "captured"


def test_callback_for_an_unknown_payment_is_not_found(client: TestClient) -> None:
    callback = {"event": "payment.captured", "payment_id": "missing"}

    response = client.post("/provider/callbacks", json=callback)

    assert response.status_code == 404
