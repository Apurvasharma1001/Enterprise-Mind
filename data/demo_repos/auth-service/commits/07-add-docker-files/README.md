# Auth Service

Logs users in to TechNova's services and issues the access tokens those services check.

> This repository is demo data for EnterpriseMind. TechNova and the people in its history are
> fictional.

## Run it

Copy `.env.example` to `.env` and set `JWT_SECRET`. Then, with Docker:

```bash
docker compose up --build
```

Without Docker, start PostgreSQL 16 and Redis 7, then:

```bash
uv sync
uv run uvicorn app.main:app --reload
```

## Test it

The tests use SQLite in memory and fakeredis, so they need no servers.

```bash
uv run pytest
```
