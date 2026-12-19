from datetime import date
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, status
from sqlalchemy.orm import Session

from app import callbacks, payments, reports
from app.database import get_session
from app.schemas import (
    Payment,
    PaymentRequest,
    ProviderCallback,
    Refund,
    RefundRequest,
    SettlementLine,
)

app = FastAPI(title="Payment Service")

SessionDependency = Annotated[Session, Depends(get_session)]


@app.post("/payments", status_code=status.HTTP_201_CREATED)
def create_payment(
    request: PaymentRequest,
    session: SessionDependency,
    idempotency_key: Annotated[str | None, Header(max_length=64)] = None,
) -> Payment:
    return payments.create_payment(session, request, idempotency_key)


@app.get("/payments/{payment_id}")
def read_payment(payment_id: str, session: SessionDependency) -> Payment:
    try:
        return payments.get_payment(session, payment_id)
    except payments.PaymentNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payment not found") from None


@app.post("/payments/{payment_id}/refunds", status_code=status.HTTP_201_CREATED)
def refund_payment(payment_id: str, request: RefundRequest, session: SessionDependency) -> Refund:
    try:
        return payments.refund_payment(session, payment_id, request)
    except payments.PaymentNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payment not found") from None
    except payments.RefundNotAllowed as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from None


@app.post("/provider/callbacks", status_code=status.HTTP_204_NO_CONTENT)
def receive_provider_callback(callback: ProviderCallback, session: SessionDependency) -> None:
    try:
        callbacks.apply_callback(session, callback)
    except payments.PaymentNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payment not found") from None


@app.get("/reports/settlement")
def read_settlement_report(day: date, session: SessionDependency) -> list[SettlementLine]:
    return reports.build_settlement_report(session, day)
