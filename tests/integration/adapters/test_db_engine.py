"""T05: the SQLite engine."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from finance_app.adapters.db.engine import make_engine


@pytest.fixture
def empty(tmp_path: Path) -> Iterator[Engine]:
    engine = make_engine(f"sqlite:///{tmp_path / 'empty.db'}")
    yield engine
    engine.dispose()


def test_foreign_keys_are_enforced_on_every_connection(empty: Engine) -> None:
    # SQLite's default is off, and the setting belongs to one connection.
    with empty.connect() as first, empty.connect() as second:
        for connection in (first, second):
            assert connection.scalar(text("PRAGMA foreign_keys")) == 1


def test_errors_do_not_print_the_stored_values(empty: Engine) -> None:
    # Values include password hashes, bank tokens and amounts; errors end up in logs.
    insert = text("INSERT INTO t VALUES (:secret)")
    with empty.begin() as connection:
        connection.execute(text("CREATE TABLE t (secret TEXT UNIQUE)"))
        connection.execute(insert, {"secret": "hunter2"})
    with pytest.raises(IntegrityError) as caught, empty.begin() as connection:
        connection.execute(insert, {"secret": "hunter2"})
    assert "hunter2" not in str(caught.value)
