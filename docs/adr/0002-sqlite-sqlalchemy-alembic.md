# ADR-0002: SQLite + SQLAlchemy 2.0 + Alembic

- Status: accepted (2026-12-18)

## Context
Two users, one household, modest data volume. One server process serves both devices.

## Decision
SQLite file database accessed through SQLAlchemy 2.0's typed ORM; schema changes through Alembic migrations.

## Consequences
- Nothing extra to install or run; backup = copy one file.
- Single writer process is fine for two users. Moving to Postgres later only means changing `DATABASE_URL` and re-testing.
- The database file holds financial data: it's gitignored and agents may not delete it.
