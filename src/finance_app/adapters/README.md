# adapters

Implementations of domain ports that do I/O: SQLite (`db/`), Plaid (`plaid/`), argon2 + Fernet (`security.py`), TOML tax tables (`tax_tables.py`), settings (`config.py`).

- Import `domain` only, never `services` or `ui`.
- Convert at the edge: database rows and Plaid JSON become domain dataclasses before leaving this layer.
- Plaid: sandbox only (`Settings.plaid_env` is pinned). Access tokens are stored encrypted, never logged.
- Schema changes go through Alembic revisions in `migrations/`.
- Integration tests in `tests/integration/adapters/` use a temporary SQLite file; Plaid tests use recorded sandbox responses.
