# Auth Service

Logs users in to TechNova's services and issues the access tokens those services check.

> This repository is demo data for EnterpriseMind. TechNova and the people in its history are
> fictional.

## API

| Method and path | What it does |
| --- | --- |
| `POST /users` | Signs a user up with an email and a password |
| `POST /login` | Logs a user in and returns an access token and a refresh token |
| `POST /token/refresh` | Swaps a refresh token for a new access token and refresh token |
| `POST /logout` | Ends a refresh token |
| `GET /users/me` | Returns the user an access token belongs to |
| `GET /health` | Answers while the service is up |

## How login works

- Passwords are stored as Argon2id hashes made with the low-memory profile of RFC 9106. A hash
  made with older parameters is upgraded at its user's next login.
- An access token is a JWT signed with HS256 that lasts 15 minutes. Send it as
  `Authorization: Bearer <token>`.
- A refresh token lasts 14 days and works once: `POST /token/refresh` returns a new pair. Redis
  keeps only a SHA-256 hash of each refresh token.
- After 5 failed logins within 15 minutes, logins for that email are refused for 15 minutes with
  `429` and a `Retry-After` header.

## Status

- [x] Sign-up with Argon2 password hashes
- [x] Login with JWT access tokens
- [x] Refresh tokens and logout
- [x] Docker files for local runs
- [x] Lockout after repeated failed logins
- [x] Higher Argon2 cost, with rehashing at login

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
