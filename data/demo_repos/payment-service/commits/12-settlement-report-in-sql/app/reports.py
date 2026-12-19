from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import PaymentRow
from app.schemas import SettlementLine


def build_settlement_report(session: Session, day: date) -> list[SettlementLine]:
    start = datetime.combine(day, time.min, tzinfo=UTC)
    query = (
        select(
            PaymentRow.currency,
            func.count(PaymentRow.id),
            func.sum(PaymentRow.amount),
            func.sum(PaymentRow.refunded_amount),
        )
        .where(PaymentRow.captured_at >= start, PaymentRow.captured_at < start + timedelta(days=1))
        .group_by(PaymentRow.currency)
        .order_by(PaymentRow.currency)
    )
    return [
        SettlementLine(
            currency=currency,
            payments=payments,
            captured=captured,
            refunded=refunded,
            net=captured - refunded,
        )
        for currency, payments, captured, refunded in session.execute(query)
    ]
