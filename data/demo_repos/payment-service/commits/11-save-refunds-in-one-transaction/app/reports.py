from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PaymentRow
from app.schemas import SettlementLine


def build_settlement_report(session: Session, day: date) -> list[SettlementLine]:
    start = datetime.combine(day, time.min, tzinfo=UTC)
    query = select(PaymentRow).where(
        PaymentRow.captured_at >= start, PaymentRow.captured_at < start + timedelta(days=1)
    )
    lines: dict[str, SettlementLine] = {}
    for payment in session.scalars(query):
        line = lines.setdefault(
            payment.currency,
            SettlementLine(currency=payment.currency, payments=0, captured=0, refunded=0, net=0),
        )
        line.payments += 1
        line.captured += payment.amount
        line.refunded += payment.refunded_amount
        line.net += payment.amount - payment.refunded_amount
    return [lines[currency] for currency in sorted(lines)]
