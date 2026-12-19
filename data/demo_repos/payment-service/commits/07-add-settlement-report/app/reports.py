from datetime import UTC, date, datetime, time, timedelta

from pymongo.database import Database

from app.schemas import SettlementLine


def build_settlement_report(database: Database, day: date) -> list[SettlementLine]:
    start = datetime.combine(day, time.min, tzinfo=UTC)
    pipeline = settlement_pipeline(start, start + timedelta(days=1))
    return [
        SettlementLine(
            currency=line["_id"],
            payments=line["payments"],
            captured=line["captured"],
            refunded=line["refunded"],
            net=line["captured"] - line["refunded"],
        )
        for line in database.payments.aggregate(pipeline)
    ]


def settlement_pipeline(start: datetime, end: datetime) -> list[dict]:
    return [
        {"$match": {"captured_at": {"$gte": start, "$lt": end}}},
        # A payment's refunded_amount can miss a refund, so the refunds are summed instead.
        {
            "$lookup": {
                "from": "refunds",
                "localField": "_id",
                "foreignField": "payment_id",
                "as": "refunds",
            }
        },
        {"$project": {"currency": 1, "amount": 1, "refunded": {"$sum": "$refunds.amount"}}},
        {
            "$group": {
                "_id": "$currency",
                "payments": {"$sum": 1},
                "captured": {"$sum": "$amount"},
                "refunded": {"$sum": "$refunded"},
            }
        },
        {"$sort": {"_id": 1}},
    ]
