# Auth Service

Logs users in to TechNova's services and issues the access tokens those services check.

> This repository is demo data for EnterpriseMind. TechNova and the people in its history are
> fictional.

## Run it

Start PostgreSQL 16 and name it in `DATABASE_URL`, then:

```bash
uv sync
uv run uvicorn app.main:app --reload
```
