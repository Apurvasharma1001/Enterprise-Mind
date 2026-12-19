from datetime import date
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from pymongo.database import Database

from app import payments, reports
from app.mongo import get_database
from app.schemas import (
    Payment,
    PaymentRequest,
    ProviderCallback,
    Refund,
    RefundRequest,
    SettlementLine,
)

app = FastAPI(title="Payment Service")

DatabaseDependency = Annotated[Database, Depends(get_database)]


@app.post("/payments", status_code=status.HTTP_201_CREATED)
def create_payment(request: PaymentRequest, database: DatabaseDependency) -> Payment:
    return payments.create_payment(database, request)


@app.get("/payments/{payment_id}")
def read_payment(payment_id: str, database: DatabaseDependency) -> Payment:
    try:
        return payments.get_payment(database, payment_id)
    except payments.PaymentNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payment not found") from None


@app.post("/payments/{payment_id}/refunds", status_code=status.HTTP_201_CREATED)
def refund_payment(payment_id: str, request: RefundRequest, database: DatabaseDependency) -> Refund:
    try:
        return payments.refund_payment(database, payment_id, request)
    except payments.PaymentNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payment not found") from None
    except payments.RefundNotAllowed as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from None


@app.post("/provider/callbacks", status_code=status.HTTP_204_NO_CONTENT)
def receive_provider_callback(callback: ProviderCallback, database: DatabaseDependency) -> None:
    try:
        payments.mark_captured(database, callback.payment_id)
    except payments.PaymentNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payment not found") from None


@app.get("/reports/settlement")
def read_settlement_report(day: date, database: DatabaseDependency) -> list[SettlementLine]:
    return reports.build_settlement_report(database, day)
