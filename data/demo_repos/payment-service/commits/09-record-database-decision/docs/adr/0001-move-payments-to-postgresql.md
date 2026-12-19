# 1. Move payments and refunds to PostgreSQL

Date: 2026-10-14

Status: Accepted

## Context

The service keeps payments and refunds in MongoDB, and two problems have come from that.

- A refund is saved in two writes: the refund, then the payment's refunded amount and status. When
  the second write fails, the refund exists and the payment still shows the old amount (issue 2).
  The retry added on 2 October makes this rarer, but the two writes are still separate.
- The settlement report is an aggregation pipeline of five stages that joins refunds to payments.
  Every change to it is slow to get right and to check (issue 3).

The data is relational: a refund belongs to one payment, and the report is a grouped sum.

## Options

1. Keep MongoDB and use multi-document transactions. This needs a replica set everywhere,
   including local runs, and the report stays a pipeline.
2. Keep MongoDB and repair mismatched payments with a nightly job. A mismatch stays visible for up
   to a day, and the report stays a pipeline.
3. Move payments and refunds to PostgreSQL. A refund and its payment are saved in one transaction,
   and the report becomes one SQL query. The Platform team already runs PostgreSQL for other
   services.

## Decision

Option 3. Payments and refunds move to PostgreSQL, with SQLAlchemy for queries and Alembic for
schema changes. The existing documents are copied once by a script, with refunds paused, and
MongoDB is removed after the copy.

## Consequences

- Every environment needs a PostgreSQL database; the compose file runs one for local work.
- Schema changes go through Alembic migrations.
- Refunds pause for the length of the copy.
