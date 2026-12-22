# Inventory API

Keeps the stock levels of the TechNova web shop, per product and warehouse, and holds stock for
orders between checkout and payment. Product pages read the levels through a Redis cache.

> This repository is demo data for EnterpriseMind. TechNova and the people in its history are
> fictional.

## API

| Method | Path                        | What it does                                                             |
| ------ | --------------------------- | ------------------------------------------------------------------------ |
| GET    | `/health`                   | Answers `{"status": "ok"}`                                               |
| GET    | `/stock/:sku`               | Units on hand, held and available of a SKU in each warehouse             |
| PUT    | `/stock/:sku/:warehouse`    | Records a stock count, such as `{"onHand": 40}`                          |
| POST   | `/reservations`             | Holds units for an order, as described below                             |
| POST   | `/reservations/:id/confirm` | Takes the held units off the units on hand, once the payment is captured |
| POST   | `/reservations/:id/release` | Puts the held units back on sale, when the payment fails                 |

## Reservations

Checkout holds the units of an order in one warehouse:

```json
{ "orderId": "order-1042", "warehouse": "delhi", "items": [{ "sku": "MUG-RED", "quantity": 2 }] }
```

Held units no longer count as available. When any item is short, nothing is held and the API
answers 409. A stock count below the units held gets 409 too, and the old count stays.

The payment service ends each reservation when the payment ends. It confirms the reservation when
CardPay captures the payment, which takes the held units off the units on hand, and releases it
when the payment fails, which puts them back on sale. A reservation ends once: a repeated call
gets 409 and changes nothing.

## Run it

```bash
docker compose up --build
```

The API listens on port 3000. PostgreSQL creates the tables from `migrations/` when its volume is
new. Apply a later migration to an existing volume with psql:

```bash
docker compose exec -T postgres psql -U inventory inventory < migrations/<file>.sql
```

To run the API outside Docker, start only the databases with `docker compose up -d postgres redis`,
then:

```bash
npm install
npm run build
npm start
```

It reads these environment variables:

| Variable       | Default                                                   |
| -------------- | --------------------------------------------------------- |
| `PORT`         | `3000`                                                    |
| `DATABASE_URL` | `postgres://inventory:inventory@localhost:5432/inventory` |
| `REDIS_URL`    | `redis://localhost:6379`                                  |

## Test it

The tests need an empty database of their own, because each test drops and recreates every table.
They read `TEST_DATABASE_URL`, which defaults to the `inventory_test` database of the Compose
PostgreSQL:

```bash
docker compose up -d postgres
docker compose exec postgres createdb -U inventory inventory_test
npm test
```

The tests run one at a time, as they share that database. They use ioredis-mock in place of
Redis, so they need no Redis server.

## Status

- [x] Stock levels per SKU and warehouse
- [x] Stock levels cached for product pages
- [x] Reservations at checkout
- [x] Confirm or release reservations when the payment ends
- [ ] Release reservations that are never confirmed
- [ ] Move stock between warehouses
