from fastapi.testclient import TestClient

NEW_PAYMENT = {"order_id": "order-1001", "amount": 249900, "currency": "INR"}


def test_new_payment_is_authorized(client: TestClient) -> None:
    response = client.post("/payments", json=NEW_PAYMENT)

    assert response.status_code == 201
    assert response.json()["status"] == "authorized"


def test_payment_can_be_read_back(client: TestClient) -> None:
    payment_id = client.post("/payments", json=NEW_PAYMENT).json()["id"]

    response = client.get(f"/payments/{payment_id}")

    assert response.json()["order_id"] == "order-1001"


def test_unknown_payment_is_not_found(client: TestClient) -> None:
    assert client.get("/payments/missing").status_code == 404


def test_capture_callback_marks_the_payment_captured(client: TestClient) -> None:
    payment_id = client.post("/payments", json=NEW_PAYMENT).json()["id"]

    callback = {"event": "payment.captured", "payment_id": payment_id}
    client.post("/provider/callbacks", json=callback)

    assert client.get(f"/payments/{payment_id}").json()["status"] == "captured"


def test_repeated_idempotency_key_returns_the_first_payment(client: TestClient) -> None:
    headers = {"Idempotency-Key": "checkout-7f3a2c"}
    first = client.post("/payments", json=NEW_PAYMENT, headers=headers).json()

    second = client.post("/payments", json=NEW_PAYMENT, headers=headers).json()

    assert second["id"] == first["id"]


def test_requests_without_a_key_create_separate_payments(client: TestClient) -> None:
    first = client.post("/payments", json=NEW_PAYMENT).json()

    second = client.post("/payments", json=NEW_PAYMENT).json()

    assert second["id"] != first["id"]
