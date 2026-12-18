"""Composition root: the only module that wires adapters into services and the UI."""

from __future__ import annotations

from finance_app.adapters.config import Settings
from finance_app.services.container import AppServices


def build_services(settings: Settings) -> AppServices:
    """Construct every adapter and bundle them for the UI."""
    raise NotImplementedError("T07")


def run() -> None:
    """Entry point for `uv run finance-app`."""
    raise NotImplementedError("T07")
