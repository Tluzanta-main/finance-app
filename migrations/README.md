# migrations

Alembic migrations. Ticket **T05** runs `uv run alembic init migrations`, points `env.py` at `finance_app.adapters.db.orm.Base.metadata`, and adds the first revision.

Rule: schema changes only through a new Alembic revision, never by editing the database by hand.
