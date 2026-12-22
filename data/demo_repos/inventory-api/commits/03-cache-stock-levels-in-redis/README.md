# Inventory API

Keeps the stock levels of the TechNova web shop, per product and warehouse. Product pages read
them through a Redis cache.

> This repository is demo data for EnterpriseMind. TechNova and the people in its history are
> fictional.

## Run it

The API needs PostgreSQL 16 and Redis 7. Create the table with `migrations/001_create_stock.sql`,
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
They read `TEST_DATABASE_URL`, which defaults to the `inventory_test` database of the same server:

```bash
createdb -U inventory inventory_test
npm test
```

The tests run one at a time, as they share that database. They use ioredis-mock in place of
Redis, so they need no Redis server.
