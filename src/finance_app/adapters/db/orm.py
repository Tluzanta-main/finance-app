"""ORM tables. T05 adds the mapped classes and the first Alembic migration."""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
