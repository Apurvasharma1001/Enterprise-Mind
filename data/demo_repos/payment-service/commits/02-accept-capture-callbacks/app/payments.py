from datetime import UTC, datetime
from uuid import uuid4

from pymongo.database import Database

from app.schemas import Payment, PaymentRequest, PaymentStatus


class PaymentNotFound(Exception):
    pass


def create_payment(database: Database, request: PaymentRequest) -> Payment:
    payment = Payment(
        id=str(uuid4()),
        order_id=request.order_id,
        amount=request.amount,
        currency=request.currency,
        status=PaymentStatus.AUTHORIZED,
        created_at=datetime.now(UTC),
    )
    database.payments.insert_one({"_id": payment.id, **payment.model_dump(exclude={"id"})})
    return payment


def get_payment(database: Database, payment_id: str) -> Payment:
    document = database.payments.find_one({"_id": payment_id})
    if document is None:
        raise PaymentNotFound(payment_id)
    return Payment.model_validate({"id": document.pop("_id"), **document})


def mark_captured(database: Database, payment_id: str) -> Payment:
    result = database.payments.update_one(
        {"_id": payment_id},
        {"$set": {"status": PaymentStatus.CAPTURED, "captured_at": datetime.now(UTC)}},
    )
    if result.matched_count == 0:
        raise PaymentNotFound(payment_id)
    return get_payment(database, payment_id)
