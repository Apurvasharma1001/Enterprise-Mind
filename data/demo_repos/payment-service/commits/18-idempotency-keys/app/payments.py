from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PaymentRow, RefundRow
from app.schemas import Payment, PaymentRequest, PaymentStatus, Refund, RefundRequest

REFUNDABLE_STATUSES = {PaymentStatus.CAPTURED, PaymentStatus.PARTIALLY_REFUNDED}


class PaymentNotFound(Exception):
    pass


class RefundNotAllowed(Exception):
    pass


def create_payment(
    session: Session, request: PaymentRequest, idempotency_key: str | None = None
) -> Payment:
    # The web shop repeats a checkout with the same key when its first request timed out.
    if idempotency_key is not None:
        query = select(PaymentRow).where(PaymentRow.idempotency_key == idempotency_key)
        existing = session.scalars(query).one_or_none()
        if existing is not None:
            return Payment.model_validate(existing)
    row = PaymentRow(
        id=str(uuid4()),
        order_id=request.order_id,
        amount=request.amount,
        currency=request.currency,
        status=PaymentStatus.AUTHORIZED,
        refunded_amount=0,
        created_at=datetime.now(UTC),
        idempotency_key=idempotency_key,
    )
    session.add(row)
    session.commit()
    return Payment.model_validate(row)


def get_payment(session: Session, payment_id: str) -> Payment:
    return Payment.model_validate(find_payment_row(session, payment_id))


def mark_captured(session: Session, payment_id: str) -> Payment:
    row = find_payment_row(session, payment_id)
    row.status = PaymentStatus.CAPTURED
    row.captured_at = datetime.now(UTC)
    session.commit()
    return Payment.model_validate(row)


def refund_payment(session: Session, payment_id: str, request: RefundRequest) -> Refund:
    # The lock holds until the commit, so two refunds of one payment cannot both start from the
    # same refunded_amount.
    payment = find_payment_row(session, payment_id, for_update=True)
    if payment.status not in REFUNDABLE_STATUSES:
        raise RefundNotAllowed("Only a captured payment can be refunded")
    refunded_amount = payment.refunded_amount + request.amount
    if refunded_amount > payment.amount:
        raise RefundNotAllowed("The refund is larger than what is left of the payment")
    refund = RefundRow(
        id=str(uuid4()),
        payment_id=payment_id,
        amount=request.amount,
        reason=request.reason,
        created_at=datetime.now(UTC),
    )
    payment.refunded_amount = refunded_amount
    payment.status = refund_status(payment.amount, refunded_amount)
    session.add(refund)
    session.commit()
    return Refund.model_validate(refund)


def refund_status(amount: int, refunded_amount: int) -> PaymentStatus:
    if refunded_amount == amount:
        return PaymentStatus.REFUNDED
    return PaymentStatus.PARTIALLY_REFUNDED


def find_payment_row(session: Session, payment_id: str, for_update: bool = False) -> PaymentRow:
    query = select(PaymentRow).where(PaymentRow.id == payment_id)
    if for_update:
        query = query.with_for_update()
    row = session.scalars(query).one_or_none()
    if row is None:
        raise PaymentNotFound(payment_id)
    return row
