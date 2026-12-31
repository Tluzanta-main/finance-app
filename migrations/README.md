# migrations

Alembic migrations for the SQLite database. The tables are defined in `src/finance_app/adapters/db/orm.py`.

- Create or update the database: `uv run alembic upgrade head`. It uses `DATABASE_URL` from the environment or `.env`, and `finance.db` in the project folder if neither is set. No other setting is needed.
- Change the schema: edit `orm.py`, then run `uv run alembic revision --autogenerate -m "what changed"` and read the result before committing it. A test fails when `orm.py` and the revisions disagree.
- Never edit the database by hand, and never edit a revision that is already on `master`.
