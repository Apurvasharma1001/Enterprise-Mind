# Changelog

## 0.1.0 - 2026-10-20

- Stock levels per SKU and warehouse: `GET /stock/:sku` and `PUT /stock/:sku/:warehouse` (#1)
- Stock levels cached in Redis for 30 seconds (#2)
- Dockerfile, and a Compose file with PostgreSQL 16 and Redis 7
