# Changelog

## Unreleased

- Reservations hold the units of an order at checkout: `POST /reservations` (#3)
- Stock levels show the units held and the units available
- A stock count below the units held is refused
- Confirm or release a reservation when the payment ends: `POST /reservations/:id/confirm` and
  `POST /reservations/:id/release` (#4)

## 0.1.0 - 2026-10-20

- Stock levels per SKU and warehouse: `GET /stock/:sku` and `PUT /stock/:sku/:warehouse` (#1)
- Stock levels cached in Redis for 30 seconds (#2)
- Dockerfile, and a Compose file with PostgreSQL 16 and Redis 7
