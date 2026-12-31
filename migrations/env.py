"""Alembic entry point: `uv run alembic upgrade head` from the project folder."""

from logging.config import fileConfig
from typing import Literal

from alembic import context
from sqlalchemy import TypeDecorator, create_engine
from sqlalchemy.pool import NullPool

from finance_app.adapters.config import DatabaseSettings
from finance_app.adapters.db.orm import Base

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)


def _plain_type(kind: str, item: object, _context: object) -> str | Literal[False]:
    """Write our own column types as the SQLAlchemy type underneath.

    A migration must keep working after the app's code changes, so it never imports it.
    """
    if kind == "type" and isinstance(item, TypeDecorator):
        return f"sa.{item.impl_instance!r}"
    return False


# Not make_engine: with foreign keys on, SQLite can delete rows while a batch migration
# replaces a table.
engine = create_engine(DatabaseSettings().database_url, poolclass=NullPool, hide_parameters=True)
with engine.connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        render_item=_plain_type,
        render_as_batch=True,  # SQLite can't alter a column in place
    )
    with context.begin_transaction():
        context.run_migrations()
