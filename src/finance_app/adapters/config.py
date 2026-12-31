"""Settings loaded from the environment / .env file."""

from __future__ import annotations

from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    """Only what Alembic needs, so migrating works before the keys below are filled in."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite:///finance.db"


class Settings(DatabaseSettings):
    plaid_client_id: SecretStr
    plaid_secret: SecretStr
    plaid_env: Literal["sandbox"] = "sandbox"  # production needs an ADR first
    app_secret_key: SecretStr
    token_encryption_key: SecretStr
    host: str = "0.0.0.0"
    port: int = 8080
