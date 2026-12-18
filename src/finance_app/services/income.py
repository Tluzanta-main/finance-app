"""Income profiles, the filing-status switch, and household take-home pay."""

from __future__ import annotations

from finance_app.domain.models import FilingStatus, HouseholdId, IncomeProfile
from finance_app.domain.ports import (
    HouseholdRepository,
    IncomeProfileRepository,
    TaxTableProvider,
)
from finance_app.domain.tax.engine import HouseholdTaxResult


def set_income_profile(profile: IncomeProfile, *, profiles: IncomeProfileRepository) -> None:
    """Save one person's salary, state, and 401k settings. Raises ValueError on bad input."""
    raise NotImplementedError("T07")


def set_filing_status(
    household_id: HouseholdId, status: FilingStatus, *, households: HouseholdRepository
) -> None:
    raise NotImplementedError("T07")


def household_take_home(
    household_id: HouseholdId,
    year: int,
    *,
    households: HouseholdRepository,
    profiles: IncomeProfileRepository,
    tax_tables: TaxTableProvider,
) -> HouseholdTaxResult:
    raise NotImplementedError("T07")
