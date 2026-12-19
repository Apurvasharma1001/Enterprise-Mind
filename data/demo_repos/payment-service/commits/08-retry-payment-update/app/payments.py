import time
from datetime import UTC, datetime
from uuid import uuid4

from pymongo.database import Database
from pymongo.errors import AutoReconnect

from app.schemas import Payment, PaymentRequest, PaymentStatus, Refund, RefundRequest

# A refund and the payment update after it are two writes, so a connection lost between them
# leaves the payment behind its refunds. Retrying the update narrows that gap.
PAYMENT_UPDATE_ATTEMPTS = 3
RETRY_WAIT_SECONDS = 0.2


class PaymentNotFound(Exception):
    pass


class RefundNotAllowed(Exception):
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


def refund_payment(database: Database, payment_id: str, request: RefundRequest) -> Refund:
    payment = get_payment(database, payment_id)
    if payment.status not in {PaymentStatus.CAPTURED, PaymentStatus.PARTIALLY_REFUNDED}:
        raise RefundNotAllowed("Only a captured payment can be refunded")
    refunded_amount = payment.refunded_amount + request.amount
    if refunded_amount > payment.amount:
        raise RefundNotAllowed("The refund is larger than what is left of the payment")
    refund = Refund(
        id=str(uuid4()),
        payment_id=payment_id,
        amount=request.amount,
        reason=request.reason,
        created_at=datetime.now(UTC),
    )
    database.refunds.insert_one({"_id": refund.id, **refund.model_dump(exclude={"id"})})
    update_refunded_amount(database, payment, refunded_amount)
    return refund


def update_refunded_amount(database: Database, payment: Payment, refunded_amount: int) -> None:
    change = {"refunded_amount": refunded_amount, "status": refund_status(payment, refunded_amount)}
    for attempt in range(1, PAYMENT_UPDATE_ATTEMPTS + 1):
        try:
            database.payments.update_one({"_id": payment.id}, {"$set": change})
            return
        except AutoReconnect:
            if attempt == PAYMENT_UPDATE_ATTEMPTS:
                raise
            time.sleep(RETRY_WAIT_SECONDS * attempt)


def refund_status(payment: Payment, refunded_amount: int) -> PaymentStatus:
    if refunded_amount == payment.amount:
        return PaymentStatus.REFUNDED
    return PaymentStatus.PARTIALLY_REFUNDED
