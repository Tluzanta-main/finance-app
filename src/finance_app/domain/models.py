"""Domain entities and enums. See docs/glossary.md for the terms."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import NewType

from finance_app.domain.money import Money

HouseholdId = NewType("HouseholdId", int)
UserId = NewType("UserId", int)
AccountId = NewType("AccountId", int)
CategoryId = NewType("CategoryId", int)
TransactionId = NewType("TransactionId", int)


class FilingStatus(StrEnum):
    SINGLE = "single"
    MARRIED_JOINT = "married_joint"


class RetirementType(StrEnum):
    TRADITIONAL = "traditional"  # pre-tax: lowers federal/state taxable wages
    ROTH = "roth"  # after-tax: no income-tax effect


class SourceKind(StrEnum):
    PLAID = "plaid"
    CSV = "csv"
    OFX = "ofx"


class CategoryKind(StrEnum):
    FIXED = "fixed"
    VARIABLE = "variable"


@dataclass(frozen=True, slots=True)
class YearMonth:
    year: int
    month: int  # 1-12

    def __post_init__(self) -> None:
        # A month that doesn't exist would match no transactions and look like an empty month.
        if type(self.year) is not int or type(self.month) is not int:
            raise TypeError(f"year and month must be ints, got {self.year!r}, {self.month!r}")
        if not 1 <= self.month <= 12:
            raise ValueError(f"month must be from 1 to 12, got {self.month}")


@dataclass(frozen=True, slots=True)
class Household:
    id: HouseholdId
    name: str
    filing_status: FilingStatus  # the single / married-filing-jointly switch


@dataclass(frozen=True, slots=True)
class User:
    id: UserId
    household_id: HouseholdId
    username: str
    display_name: str


@dataclass(frozen=True, slots=True)
class IncomeProfile:
    user_id: UserId
    tax_year: int
    gross_annual: Money
    state: str  # two-letter code, e.g. "OK"
    retirement_pct: Decimal  # 0.11 means 11% of gross
    retirement_type: RetirementType


@dataclass(frozen=True, slots=True)
class Account:
    id: AccountId
    household_id: HouseholdId
    owner_id: UserId
    name: str
    source: SourceKind
    external_ref: str  # e.g. Plaid account_id


@dataclass(frozen=True, slots=True)
class Category:
    id: CategoryId
    household_id: HouseholdId
    name: str
    kind: CategoryKind


@dataclass(frozen=True, slots=True)
class Transaction:
    id: TransactionId
    account_id: AccountId
    owner_id: UserId
    posted: date
    amount: Money  # positive = money spent, negative = refund/credit
    merchant: str
    description: str
    category_id: CategoryId | None
    external_id: str  # dedupe key from the source
    source: SourceKind


@dataclass(frozen=True, slots=True)
class Budget:
    household_id: HouseholdId
    category_id: CategoryId
    month: YearMonth
    planned: Money  # never negative: that would add to the leftover

    def __post_init__(self) -> None:
        if type(self.planned) is not Money:
            raise TypeError(f"planned must be Money, got {type(self.planned).__name__}")
        if self.planned.cents < 0:
            raise ValueError(f"planned must not be negative, got {self.planned.to_decimal()}")


DEFAULT_CATEGORIES: tuple[tuple[str, CategoryKind], ...] = (
    ("Rent", CategoryKind.FIXED),
    ("Utilities", CategoryKind.FIXED),
    ("Car", CategoryKind.FIXED),
    ("Subscriptions", CategoryKind.FIXED),
    ("Groceries", CategoryKind.VARIABLE),
    ("Miscellaneous", CategoryKind.VARIABLE),
)
