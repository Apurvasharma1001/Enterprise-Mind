from fastapi.testclient import TestClient


def capture_payment(client: TestClient, amount: int) -> str:
    payment = {"order_id": "order-2001", "amount": amount}
    payment_id = client.post("/payments", json=payment).json()["id"]
    callback = {"event": "payment.captured", "payment_id": payment_id}
    client.post("/provider/callbacks", json=callback)
    return payment_id


def test_partial_refund_leaves_the_rest_of_the_payment(client: TestClient) -> None:
    payment_id = capture_payment(client, 100000)

    response = client.post(f"/payments/{payment_id}/refunds", json={"amount": 40000})

    assert response.status_code == 201
    payment = client.get(f"/payments/{payment_id}").json()
    assert (payment["status"], payment["refunded_amount"]) == ("partially_refunded", 40000)


def test_refunds_that_use_up_the_payment_mark_it_refunded(client: TestClient) -> None:
    payment_id = capture_payment(client, 100000)
    client.post(f"/payments/{payment_id}/refunds", json={"amount": 40000})

    client.post(f"/payments/{payment_id}/refunds", json={"amount": 60000})

    assert client.get(f"/payments/{payment_id}").json()["status"] == "refunded"


def test_refund_larger_than_what_is_left_is_refused(client: TestClient) -> None:
    payment_id = capture_payment(client, 100000)
    client.post(f"/payments/{payment_id}/refunds", json={"amount": 70000})

    response = client.post(f"/payments/{payment_id}/refunds", json={"amount": 40000})

    assert response.status_code == 409


def test_payment_that_is_not_captured_cannot_be_refunded(client: TestClient) -> None:
    payment = {"order_id": "order-2002", "amount": 5000}
    payment_id = client.post("/payments", json=payment).json()["id"]

    response = client.post(f"/payments/{payment_id}/refunds", json={"amount": 5000})

    assert response.status_code == 409
