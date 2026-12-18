"""Tax-rule data types. Values come from tax_tables/<year>.toml (ADR-0004); no file I/O here."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from finance_app.domain.models import FilingStatus
from finance_app.domain.money import Money


@dataclass(frozen=True, slots=True)
class Bracket:
    """Income at or above `floor` (up to the next bracket's floor) is taxed at `rate`."""

    floor: Money
    rate: Decimal


@dataclass(frozen=True, slots=True)
class FederalRules:
    standard_deduction: Mapping[FilingStatus, Money]
    brackets: Mapping[FilingStatus, tuple[Bracket, ...]]


@dataclass(frozen=True, slots=True)
class FicaRules:
    ss_rate: Decimal
    ss_wage_base: Money
    medicare_rate: Decimal
    additional_medicare_rate: Decimal
    additional_medicare_threshold: Mapping[FilingStatus, Money]


@dataclass(frozen=True, slots=True)
class StateRules:
    code: str  # "OK"
    standard_deduction: Mapping[FilingStatus, Money]
    personal_exemption: Money
    brackets: Mapping[FilingStatus, tuple[Bracket, ...]]  # empty tuple = no income tax


@dataclass(frozen=True, slots=True)
class TaxYearTable:
    year: int
    federal: FederalRules
    fica: FicaRules
    retirement_deferral_limit: Money  # IRS employee 401k limit
    states: Mapping[str, StateRules]
    sources: Mapping[str, str]  # rule name -> official source URL
