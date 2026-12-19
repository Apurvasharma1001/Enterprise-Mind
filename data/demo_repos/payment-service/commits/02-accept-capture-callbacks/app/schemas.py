from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class PaymentStatus(StrEnum):
    AUTHORIZED = "authorized"
    CAPTURED = "captured"


class PaymentRequest(BaseModel):
    order_id: str = Field(min_length=1)
    # Amounts are in paise, so they are whole numbers and never need rounding.
    amount: int = Field(gt=0)
    currency: str = Field(default="INR", pattern="^[A-Z]{3}$")


class Payment(BaseModel):
    id: str
    order_id: str
    amount: int
    currency: str
    status: PaymentStatus
    created_at: datetime
    captured_at: datetime | None = None


class ProviderCallback(BaseModel):
    """What CardPay sends when it has captured a payment."""

    event: Literal["payment.captured"]
    payment_id: str
