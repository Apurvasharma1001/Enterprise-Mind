# Inventory API

Keeps the stock levels of the TechNova web shop, per product and warehouse.

> This repository is demo data for EnterpriseMind. TechNova and the people in its history are
> fictional.

## Run it

Create the table in PostgreSQL 16 with `migrations/001_create_stock.sql`, and set `DATABASE_URL`
if the database is not `postgres://inventory:inventory@localhost:5432/inventory`. Then:

```bash
npm install
npm run build
npm start
```

## Test it

The tests need an empty database of their own, because each test drops and recreates every table.
They read `TEST_DATABASE_URL`, which defaults to the `inventory_test` database of the same server:

```bash
createdb -U inventory inventory_test
npm test
```

The tests run one at a time, as they share that database.
