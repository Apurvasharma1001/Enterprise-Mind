from datetime import UTC, datetime

from fastapi.testclient import TestClient


def capture_payment(client: TestClient, amount: int, currency: str = "INR") -> str:
    payment = {"order_id": "order-4001", "amount": amount, "currency": currency}
    payment_id = client.post("/payments", json=payment).json()["id"]
    callback = {"event": "payment.captured", "payment_id": payment_id}
    client.post("/provider/callbacks", json=callback)
    return payment_id


def test_report_sums_captures_and_refunds_by_currency(client: TestClient) -> None:
    refunded_payment_id = capture_payment(client, 100000)
    capture_payment(client, 50000)
    capture_payment(client, 2000, currency="USD")
    client.post(f"/payments/{refunded_payment_id}/refunds", json={"amount": 30000})

    today = datetime.now(UTC).date().isoformat()
    response = client.get("/reports/settlement", params={"day": today})

    assert response.json() == [
        {"currency": "INR", "payments": 2, "captured": 150000, "refunded": 30000, "net": 120000},
        {"currency": "USD", "payments": 1, "captured": 2000, "refunded": 0, "net": 2000},
    ]


def test_report_leaves_out_payments_captured_on_other_days(client: TestClient) -> None:
    capture_payment(client, 100000)

    response = client.get("/reports/settlement", params={"day": "2026-01-01"})

    assert response.json() == []
