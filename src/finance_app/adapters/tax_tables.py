"""Load tax_tables/<year>.toml into domain TaxYearTable objects."""

from __future__ import annotations

from pathlib import Path

from finance_app.domain.tax.tables import TaxYearTable


class TomlTaxTableProvider:
    """Implements domain.ports.TaxTableProvider."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def for_year(self, year: int) -> TaxYearTable:
        """Raises FileNotFoundError if the year has no table, ValueError if it is malformed."""
        raise NotImplementedError("T02")
