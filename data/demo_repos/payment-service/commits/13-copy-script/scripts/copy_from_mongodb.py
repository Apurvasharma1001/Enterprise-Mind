"""Copy payments and refunds from MongoDB to PostgreSQL, once, before MongoDB is removed.

Pause refunds, then run:  uv run python -m scripts.copy_from_mongodb
"""

from collections import Counter

from sqlalchemy.orm import Session

from app.database import get_engine
from app.models import PaymentRow, RefundRow
from app.mongo import get_database
from app.payments import refund_status


def main() -> None:
    mongo = get_database()
    refunds = list(mongo.refunds.find())
    # Summed from the refunds themselves, which also repairs the payments whose refunded_amount
    # missed a refund when the second write failed.
    refunded_of_payment: Counter[str] = Counter()
    for refund in refunds:
        refunded_of_payment[refund["payment_id"]] += refund["amount"]
    with Session(get_engine()) as session:
        payment_count = 0
        for payment in mongo.payments.find():
            session.add(payment_row(payment, refunded_of_payment[payment["_id"]]))
            payment_count += 1
        # The payments must be written before the refunds that point at them.
        session.flush()
        session.add_all(refund_row(refund) for refund in refunds)
        session.commit()
    print(f"Copied {payment_count} payments and {len(refunds)} refunds")


def payment_row(document: dict, refunded_amount: int) -> PaymentRow:
    status = document["status"]
    if refunded_amount > 0:
        status = refund_status(document["amount"], refunded_amount)
    return PaymentRow(
        id=document["_id"],
        order_id=document["order_id"],
        amount=document["amount"],
        currency=document["currency"],
        status=status,
        refunded_amount=refunded_amount,
        created_at=document["created_at"],
        captured_at=document.get("captured_at"),
    )


def refund_row(document: dict) -> RefundRow:
    return RefundRow(
        id=document["_id"],
        payment_id=document["payment_id"],
        amount=document["amount"],
        reason=document["reason"],
        created_at=document["created_at"],
    )


if __name__ == "__main__":
    main()
