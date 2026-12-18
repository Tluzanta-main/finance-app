"""Engine and session factory."""

from __future__ import annotations

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker


def make_engine(url: str) -> Engine:
    """SQLite engine with foreign keys enabled."""
    raise NotImplementedError("T05")


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    raise NotImplementedError("T05")
