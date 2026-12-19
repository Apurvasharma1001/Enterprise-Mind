from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class PaymentStatus(StrEnum):
    AUTHORIZED = "authorized"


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
