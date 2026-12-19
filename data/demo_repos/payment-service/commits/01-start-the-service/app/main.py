from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from pymongo.database import Database

from app import payments
from app.mongo import get_database
from app.schemas import Payment, PaymentRequest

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
