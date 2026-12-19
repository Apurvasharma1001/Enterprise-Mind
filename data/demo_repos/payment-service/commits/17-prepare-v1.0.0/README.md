# Payment Service

Records card payments for the TechNova web shop.

> This repository is demo data for EnterpriseMind. TechNova and the people in its history are
> fictional.

## API

| Method and path | What it does |
| --- | --- |
| `POST /payments` | Records an authorized payment |
| `GET /payments/{payment_id}` | Reads a payment |
| `POST /payments/{payment_id}/refunds` | Refunds all or part of a captured payment |
| `POST /provider/callbacks` | Receives CardPay's capture callbacks |
| `GET /reports/settlement?day=YYYY-MM-DD` | Sums a day's captured payments by currency |

Amounts are in paise.

## Status

- [x] Create and read payments
- [x] Capture payments from CardPay callbacks
- [x] Partial refunds
- [x] Daily settlement report
- [ ] Idempotency keys on `POST /payments`
- [ ] Retries for failed provider callbacks

## Run it

With Docker:

```bash
docker compose up --build
```

Without Docker, start PostgreSQL 16 and name it in `DATABASE_URL` (see `.env.example`), then:

```bash
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

## Test it

The tests use SQLite in memory, so they need no database server.

```bash
uv run pytest
```

## Decisions

- [ADR 0001: Move payments and refunds to PostgreSQL](docs/adr/0001-move-payments-to-postgresql.md)
