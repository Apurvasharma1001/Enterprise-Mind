# Payment Service

Records card payments for the TechNova web shop.

> This repository is demo data for EnterpriseMind. TechNova and the people in its history are
> fictional.

## Run it

```bash
uv sync
uv run uvicorn app.main:app --reload
```

The service needs a MongoDB server, which `MONGO_URL` names; see `app/config.py`.
