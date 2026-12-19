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

Amounts are in paise.

## Status

- [x] Create and read payments
- [x] Capture payments from CardPay callbacks
- [x] Partial refunds
- [ ] Daily settlement report
- [ ] Idempotency keys on `POST /payments`
- [ ] Retries for failed provider callbacks

## Run it

With Docker:

```bash
docker compose up --build
```

Without Docker, start a MongoDB server and name it in `MONGO_URL`, then:

```bash
uv sync
uv run uvicorn app.main:app --reload
```

## Test it

```bash
uv run pytest
```
