# Changelog

## 1.1.0 (2026-09-23)

- Repeated failed logins lock an email for 15 minutes
- New passwords are hashed with the low-memory profile of RFC 9106; older hashes are upgraded at
  login

## 1.0.0 (2026-05-13)

- Sign-up, with passwords stored as Argon2id hashes
- Login with JWT access tokens that last 15 minutes
- Refresh tokens in Redis that work once, and logout
- Dockerfile and compose file for local runs
