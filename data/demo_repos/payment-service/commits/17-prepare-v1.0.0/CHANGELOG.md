# Changelog

## 1.0.0 (2026-11-14)

- Payments and refunds are stored in PostgreSQL; MongoDB is no longer used
- A refund and its payment are saved in one transaction
- Daily settlement report, built with one SQL query
- Schema changes through Alembic migrations

## 0.1.0 (2026-09-12)

- Create and read payments
- Capture payments from CardPay callbacks
- Partial refunds
- Dockerfile and compose file for local runs
