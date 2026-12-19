# Payment Service

Records card payments for the TechNova web shop.

> This repository is demo data for EnterpriseMind. TechNova and the people in its history are
> fictional.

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
