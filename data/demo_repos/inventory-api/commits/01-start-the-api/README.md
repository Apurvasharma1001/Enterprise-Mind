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
