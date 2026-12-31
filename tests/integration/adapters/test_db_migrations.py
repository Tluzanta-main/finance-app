"""T05: the Alembic migrations build exactly the tables the ORM maps."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from finance_app.adapters.db.orm import Base

ROOT = Path(__file__).resolve().parents[3]
TABLES = {
    "accounts",
    "budgets",
    "categories",
    "households",
    "income_profiles",
    "transactions",
    "users",
}


@pytest.fixture
def database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty database that Alembic finds through DATABASE_URL, with no .env to help it."""
    path = tmp_path / "fresh.db"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path}")
    for name in ("PLAID_CLIENT_ID", "PLAID_SECRET", "APP_SECRET_KEY", "TOKEN_ENCRYPTION_KEY"):
        monkeypatch.delenv(name, raising=False)
    return path


@pytest.fixture
def config() -> Config:
    return Config(ROOT / "alembic.ini")


def _tables(path: Path) -> set[str]:
    engine = create_engine(f"sqlite:///{path}")
    try:
        return set(inspect(engine).get_table_names()) - {"alembic_version"}
    finally:
        engine.dispose()


def test_upgrade_creates_every_table_without_needing_any_secret(
    database: Path, config: Config
) -> None:
    command.upgrade(config, "head")
    assert _tables(database) == TABLES
    assert set(Base.metadata.tables) == TABLES


def test_the_models_and_the_migrations_agree(database: Path, config: Config) -> None:
    command.upgrade(config, "head")
    command.check(config)  # raises when a model changed without a new revision


def test_downgrade_removes_everything(database: Path, config: Config) -> None:
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    assert _tables(database) == set()


def test_no_revision_depends_on_the_app() -> None:
    # An old revision has to keep building the same tables after the app's code changes.
    revisions = list((ROOT / "migrations" / "versions").glob("*.py"))
    assert revisions
    for path in revisions:
        assert "finance_app" not in path.read_text(encoding="utf-8"), path.name
