from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class PaymentStatus(StrEnum):
    AUTHORIZED = "authorized"
    CAPTURED = "captured"
    PARTIALLY_REFUNDED = "partially_refunded"
    REFUNDED = "refunded"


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
    refunded_amount: int = 0
    created_at: datetime
    captured_at: datetime | None = None


class RefundRequest(BaseModel):
    amount: int = Field(gt=0)
    reason: str = ""


class Refund(BaseModel):
    id: str
    payment_id: str
    amount: int
    reason: str
    created_at: datetime


class ProviderCallback(BaseModel):
    """What CardPay sends when it has captured a payment."""

    event: Literal["payment.captured"]
    payment_id: str


class SettlementLine(BaseModel):
    """The payments captured on one day in one currency."""

    currency: str
    payments: int
    captured: int
    refunded: int
    net: int
