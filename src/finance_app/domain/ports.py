"""Interfaces the domain needs from the outside world. Adapters implement these."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from finance_app.domain.models import (
    Account,
    AccountId,
    Budget,
    Category,
    CategoryId,
    Household,
    HouseholdId,
    IncomeProfile,
    SourceKind,
    Transaction,
    TransactionId,
    User,
    UserId,
    YearMonth,
)
from finance_app.domain.money import Money
from finance_app.domain.tax.tables import TaxYearTable

# --- Ingestion -------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class IncomingTransaction:
    external_id: str
    posted: date
    amount: Money  # positive = spent
    merchant: str
    description: str
    source_category: str | None  # e.g. Plaid personal_finance_category.detailed


@dataclass(frozen=True, slots=True)
class SyncBatch:
    added: Sequence[IncomingTransaction]
    modified: Sequence[IncomingTransaction]
    removed_external_ids: Sequence[str]
    next_cursor: str


class TransactionSource(Protocol):
    """Plaid now; CSV/OFX later (ADR-0005)."""

    @property
    def kind(self) -> SourceKind: ...

    def fetch(self, account: Account, cursor: str | None) -> SyncBatch: ...


@dataclass(frozen=True, slots=True)
class LinkedAccount:
    external_ref: str
    name: str


class BankLinkGateway(Protocol):
    def create_link_token(self, user_id: UserId) -> str: ...

    def exchange_public_token(self, public_token: str) -> tuple[str, list[LinkedAccount]]:
        """Returns (access_token, accounts)."""
        ...


# --- Security --------------------------------------------------------------------


class TokenCipher(Protocol):
    def encrypt(self, plain: str) -> bytes: ...

    def decrypt(self, token: bytes) -> str: ...


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str: ...

    def verify(self, hashed: str, password: str) -> bool: ...


# --- Tax data --------------------------------------------------------------------


class TaxTableProvider(Protocol):
    def for_year(self, year: int) -> TaxYearTable: ...


# --- Repositories (household-scoped; tests/unit/domain/test_ports.py lists the exceptions) ---
# An unknown id raises LookupError. Data the store refuses, such as a taken username or another
# household's category, raises ValueError and stores nothing.


class HouseholdRepository(Protocol):
    def get(self, household_id: HouseholdId) -> Household: ...

    def save(self, household: Household) -> None:
        """Insert or update. A new household starts with DEFAULT_CATEGORIES."""
        ...


class UserRepository(Protocol):
    def get(self, user_id: UserId) -> User: ...

    def by_username(self, username: str) -> tuple[User, str] | None:
        """(user, password_hash) or None."""
        ...

    def add(
        self, household_id: HouseholdId, username: str, display_name: str, password_hash: str
    ) -> User: ...

    def in_household(self, household_id: HouseholdId) -> list[User]: ...


class IncomeProfileRepository(Protocol):
    def for_household(self, household_id: HouseholdId, tax_year: int) -> list[IncomeProfile]: ...

    def save(self, profile: IncomeProfile) -> None: ...


class AccountRepository(Protocol):
    def get(self, account_id: AccountId) -> Account: ...

    def in_household(self, household_id: HouseholdId) -> list[Account]: ...

    def add_linked(
        self,
        household_id: HouseholdId,
        owner_id: UserId,
        source: SourceKind,
        linked: Sequence[LinkedAccount],
        encrypted_access_token: bytes,
    ) -> list[Account]: ...

    def access_token(self, account_id: AccountId) -> bytes:
        """Encrypted Plaid access token for the account's item."""
        ...


class CategoryRepository(Protocol):
    def in_household(self, household_id: HouseholdId) -> list[Category]: ...

    def by_name(self, household_id: HouseholdId, name: str) -> Category | None: ...


class BudgetRepository(Protocol):
    def for_month(self, household_id: HouseholdId, month: YearMonth) -> list[Budget]: ...

    def save(self, budget: Budget) -> None: ...


class TransactionRepository(Protocol):
    def upsert_many(
        self,
        account: Account,
        incoming: Sequence[IncomingTransaction],
        categorize: dict[str, CategoryId | None],
    ) -> int:
        """Insert or update by external_id; `categorize` maps external_id -> category.

        A category chosen with `set_category` is kept, and so is the category of a stored
        transaction that `categorize` leaves out. Returns how many transactions were written.
        """
        ...

    def remove_by_external_ids(self, account_id: AccountId, external_ids: Sequence[str]) -> int: ...

    def list_for_month(
        self, household_id: HouseholdId, month: YearMonth, owner: UserId | None = None
    ) -> list[Transaction]: ...

    def set_category(self, transaction_id: TransactionId, category_id: CategoryId | None) -> None:
        """A person's own choice (None = no category). Later syncs don't change it."""
        ...

    def get_cursor(self, account_id: AccountId) -> str | None: ...

    def set_cursor(self, account_id: AccountId, cursor: str) -> None: ...
