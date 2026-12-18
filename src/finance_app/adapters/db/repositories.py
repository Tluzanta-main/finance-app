"""SQLAlchemy implementations of the domain repository ports. Every query is household-scoped."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy.orm import Session, sessionmaker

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
from finance_app.domain.ports import IncomingTransaction, LinkedAccount


class _SqlRepository:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions


class SqlHouseholdRepository(_SqlRepository):
    def get(self, household_id: HouseholdId) -> Household:
        raise NotImplementedError("T05")

    def save(self, household: Household) -> None:
        raise NotImplementedError("T05")


class SqlUserRepository(_SqlRepository):
    def get(self, user_id: UserId) -> User:
        raise NotImplementedError("T05")

    def by_username(self, username: str) -> tuple[User, str] | None:
        raise NotImplementedError("T05")

    def add(
        self, household_id: HouseholdId, username: str, display_name: str, password_hash: str
    ) -> User:
        raise NotImplementedError("T05")

    def in_household(self, household_id: HouseholdId) -> list[User]:
        raise NotImplementedError("T05")


class SqlIncomeProfileRepository(_SqlRepository):
    def for_household(self, household_id: HouseholdId, tax_year: int) -> list[IncomeProfile]:
        raise NotImplementedError("T05")

    def save(self, profile: IncomeProfile) -> None:
        raise NotImplementedError("T05")


class SqlAccountRepository(_SqlRepository):
    def get(self, account_id: AccountId) -> Account:
        raise NotImplementedError("T05")

    def in_household(self, household_id: HouseholdId) -> list[Account]:
        raise NotImplementedError("T05")

    def add_linked(
        self,
        household_id: HouseholdId,
        owner_id: UserId,
        source: SourceKind,
        linked: Sequence[LinkedAccount],
        encrypted_access_token: bytes,
    ) -> list[Account]:
        raise NotImplementedError("T05")

    def access_token(self, account_id: AccountId) -> bytes:
        raise NotImplementedError("T05")


class SqlCategoryRepository(_SqlRepository):
    def in_household(self, household_id: HouseholdId) -> list[Category]:
        raise NotImplementedError("T05")

    def by_name(self, household_id: HouseholdId, name: str) -> Category | None:
        raise NotImplementedError("T05")


class SqlBudgetRepository(_SqlRepository):
    def for_month(self, household_id: HouseholdId, month: YearMonth) -> list[Budget]:
        raise NotImplementedError("T05")

    def save(self, budget: Budget) -> None:
        raise NotImplementedError("T05")


class SqlTransactionRepository(_SqlRepository):
    def upsert_many(
        self,
        account: Account,
        incoming: Sequence[IncomingTransaction],
        categorize: dict[str, CategoryId | None],
    ) -> int:
        raise NotImplementedError("T05")

    def remove_by_external_ids(self, account_id: AccountId, external_ids: Sequence[str]) -> int:
        raise NotImplementedError("T05")

    def list_for_month(
        self, household_id: HouseholdId, month: YearMonth, owner: UserId | None = None
    ) -> list[Transaction]:
        raise NotImplementedError("T05")

    def set_category(self, transaction_id: TransactionId, category_id: CategoryId | None) -> None:
        raise NotImplementedError("T05")

    def get_cursor(self, account_id: AccountId) -> str | None:
        raise NotImplementedError("T05")

    def set_cursor(self, account_id: AccountId, cursor: str) -> None:
        raise NotImplementedError("T05")
