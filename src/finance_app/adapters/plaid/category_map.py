"""Map Plaid personal-finance categories onto the app's category names."""

from __future__ import annotations


def map_plaid_category(primary: str, detailed: str) -> str | None:
    """Our category name (e.g. "Groceries"), or None to leave uncategorized."""
    raise NotImplementedError("T09")
