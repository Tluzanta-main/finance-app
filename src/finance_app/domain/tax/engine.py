"""Salary -> take-home pay. Pure functions; results are estimates."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from finance_app.domain.models import FilingStatus, RetirementType, UserId
from finance_app.domain.money import Money
from finance_app.domain.tax.tables import Bracket, FicaRules, TaxYearTable


@dataclass(frozen=True, slots=True)
class PersonTaxInput:
    user_id: UserId
    gross_annual: Money
    state: str
    retirement_pct: Decimal
    retirement_type: RetirementType


@dataclass(frozen=True, slots=True)
class TaxBreakdown:
    """Yearly amounts unless produced by `monthly()`. net = gross - retirement - all taxes."""

    gross: Money
    retirement: Money
    federal: Money
    state: Money
    social_security: Money
    medicare: Money
    additional_medicare: Money
    net: Money

    def monthly(self) -> TaxBreakdown:
        raise NotImplementedError("T03")


@dataclass(frozen=True, slots=True)
class HouseholdTaxResult:
    filing_status: FilingStatus
    per_person: Mapping[UserId, TaxBreakdown]
    combined: TaxBreakdown


def progressive_tax(taxable: Money, brackets: Sequence[Bracket]) -> Money:
    """Tax on `taxable` across ascending brackets. Zero if taxable <= 0 or no brackets."""
    raise NotImplementedError("T03")


def retirement_contribution(gross: Money, pct: Decimal, limit: Money) -> Money:
    """gross x pct, capped at the IRS employee deferral limit."""
    raise NotImplementedError("T03")


def fica(gross: Money, rules: FicaRules, status: FilingStatus) -> tuple[Money, Money, Money]:
    """(social_security, medicare, additional_medicare) for one person. Never reduced by 401k."""
    raise NotImplementedError("T03")


def compute_household_tax(
    people: Sequence[PersonTaxInput],
    status: FilingStatus,
    table: TaxYearTable,
) -> HouseholdTaxResult:
    """Per-person and combined take-home.

    SINGLE: each person taxed separately.
    MARRIED_JOINT: federal and state income tax on combined taxable income with joint brackets,
    split per person by share of taxable income. FICA is always per person.
    Traditional 401k lowers taxable wages; Roth does not.

    Raises ValueError for MARRIED_JOINT with different states, or a state missing from `table`.
    """
    raise NotImplementedError("T03")
