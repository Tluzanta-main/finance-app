"""SQLAlchemy implementations of the domain repository ports.

Lists are household-scoped. The methods that take only an id are listed in
tests/unit/domain/test_ports.py; the caller must have got that id from its own household.

Every method is one database transaction: it either stores everything or nothing. Services can't
import SQLAlchemy, so an unknown id is a LookupError and refused data is a ValueError.
"""

from __future__ import annotations

import calendar
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from datetime import date

from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from finance_app.adapters.db.orm import (
    AccountRow,
    Base,
    BudgetRow,
    CategoryRow,
    HouseholdRow,
    IncomeProfileRow,
    TransactionRow,
    UserRow,
)
from finance_app.domain.models import (
    DEFAULT_CATEGORIES,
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


def _existing[Row: Base](session: Session, table: type[Row], row_id: int) -> Row:
    row = session.get(table, row_id)
    if row is None:
        raise LookupError(f"no such row in {table.__tablename__}: {row_id}")
    return row


def _to_user(row: UserRow) -> User:
    return User(row.id, row.household_id, row.username, row.display_name)


def _to_account(row: AccountRow) -> Account:
    return Account(
        id=row.id,
        household_id=row.household_id,
        owner_id=row.owner_id,
        name=row.name,
        source=row.source,
        external_ref=row.external_ref,
    )


def _to_category(row: CategoryRow) -> Category:
    return Category(row.id, row.household_id, row.name, row.kind)


class _SqlRepository:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    @contextmanager
    def _writing(self, if_refused: str = "the database refused the change") -> Generator[Session]:
        """One transaction. A broken unique or foreign key becomes ValueError(if_refused).

        IMMEDIATE takes SQLite's write lock before the first read, so another thread can't change
        what this one has just looked up.
        """
        try:
            with self._sessions.begin() as session:
                session.execute(text("BEGIN IMMEDIATE"))
                yield session
        except IntegrityError as error:
            raise ValueError(if_refused) from error


class SqlHouseholdRepository(_SqlRepository):
    def get(self, household_id: HouseholdId) -> Household:
        with self._sessions() as session:
            row = _existing(session, HouseholdRow, household_id)
            return Household(row.id, row.name, row.filing_status)

    def save(self, household: Household) -> None:
        with self._writing() as session:
            is_new = session.get(HouseholdRow, household.id) is None
            session.merge(
                HouseholdRow(
                    id=household.id, name=household.name, filing_status=household.filing_status
                )
            )
            if is_new:
                session.flush()  # the categories point at the household
                session.add_all(
                    CategoryRow(household_id=household.id, name=name, kind=kind)
                    for name, kind in DEFAULT_CATEGORIES
                )


class SqlUserRepository(_SqlRepository):
    def get(self, user_id: UserId) -> User:
        with self._sessions() as session:
            return _to_user(_existing(session, UserRow, user_id))

    def by_username(self, username: str) -> tuple[User, str] | None:
        with self._sessions() as session:
            row = session.scalar(select(UserRow).where(UserRow.username == username))
            return None if row is None else (_to_user(row), row.password_hash)

    def add(
        self, household_id: HouseholdId, username: str, display_name: str, password_hash: str
    ) -> User:
        with self._writing(f"username {username!r} is already taken") as session:
            _existing(session, HouseholdRow, household_id)
            row = UserRow(
                household_id=household_id,
                username=username,
                display_name=display_name,
                password_hash=password_hash,
            )
            session.add(row)
            session.flush()
            return _to_user(row)

    def in_household(self, household_id: HouseholdId) -> list[User]:
        query = select(UserRow).where(UserRow.household_id == household_id).order_by(UserRow.id)
        with self._sessions() as session:
            return [_to_user(row) for row in session.scalars(query)]


class SqlIncomeProfileRepository(_SqlRepository):
    def for_household(self, household_id: HouseholdId, tax_year: int) -> list[IncomeProfile]:
        query = (
            select(IncomeProfileRow)
            .join(UserRow, UserRow.id == IncomeProfileRow.user_id)
            .where(UserRow.household_id == household_id, IncomeProfileRow.tax_year == tax_year)
            .order_by(IncomeProfileRow.user_id)
        )
        with self._sessions() as session:
            return [
                IncomeProfile(
                    user_id=row.user_id,
                    tax_year=row.tax_year,
                    gross_annual=row.gross_annual,
                    state=row.state,
                    retirement_pct=row.retirement_pct,
                    retirement_type=row.retirement_type,
                )
                for row in session.scalars(query)
            ]

    def save(self, profile: IncomeProfile) -> None:
        with self._writing() as session:
            _existing(session, UserRow, profile.user_id)
            session.merge(
                IncomeProfileRow(
                    user_id=profile.user_id,
                    tax_year=profile.tax_year,
                    gross_annual=profile.gross_annual,
                    state=profile.state,
                    retirement_pct=profile.retirement_pct,
                    retirement_type=profile.retirement_type,
                )
            )


class SqlAccountRepository(_SqlRepository):
    def get(self, account_id: AccountId) -> Account:
        with self._sessions() as session:
            return _to_account(_existing(session, AccountRow, account_id))

    def in_household(self, household_id: HouseholdId) -> list[Account]:
        query = (
            select(AccountRow)
            .where(AccountRow.household_id == household_id)
            .order_by(AccountRow.id)
        )
        with self._sessions() as session:
            return [_to_account(row) for row in session.scalars(query)]

    def add_linked(
        self,
        household_id: HouseholdId,
        owner_id: UserId,
        source: SourceKind,
        linked: Sequence[LinkedAccount],
        encrypted_access_token: bytes,
    ) -> list[Account]:
        with self._writing("one of these accounts is already linked") as session:
            if _existing(session, UserRow, owner_id).household_id != household_id:
                raise LookupError(f"no such user in household {household_id}: {owner_id}")
            rows = [
                AccountRow(
                    household_id=household_id,
                    owner_id=owner_id,
                    name=account.name,
                    source=source,
                    external_ref=account.external_ref,
                    encrypted_access_token=encrypted_access_token,
                )
                for account in linked
            ]
            session.add_all(rows)
            session.flush()
            return [_to_account(row) for row in rows]

    def access_token(self, account_id: AccountId) -> bytes:
        with self._sessions() as session:
            return _existing(session, AccountRow, account_id).encrypted_access_token


class SqlCategoryRepository(_SqlRepository):
    def in_household(self, household_id: HouseholdId) -> list[Category]:
        query = (
            select(CategoryRow)
            .where(CategoryRow.household_id == household_id)
            .order_by(CategoryRow.id)
        )
        with self._sessions() as session:
            return [_to_category(row) for row in session.scalars(query)]

    def by_name(self, household_id: HouseholdId, name: str) -> Category | None:
        query = select(CategoryRow).where(
            CategoryRow.household_id == household_id, CategoryRow.name == name
        )
        with self._sessions() as session:
            row = session.scalar(query)
            return None if row is None else _to_category(row)


class SqlBudgetRepository(_SqlRepository):
    def for_month(self, household_id: HouseholdId, month: YearMonth) -> list[Budget]:
        query = (
            select(BudgetRow)
            .where(
                BudgetRow.household_id == household_id,
                BudgetRow.year == month.year,
                BudgetRow.month == month.month,
            )
            .order_by(BudgetRow.category_id)
        )
        with self._sessions() as session:
            return [
                Budget(row.household_id, row.category_id, month, row.planned)
                for row in session.scalars(query)
            ]

    def save(self, budget: Budget) -> None:
        refused = f"category {budget.category_id} is not in household {budget.household_id}"
        with self._writing(refused) as session:
            session.merge(
                BudgetRow(
                    household_id=budget.household_id,
                    category_id=budget.category_id,
                    year=budget.month.year,
                    month=budget.month.month,
                    planned=budget.planned,
                )
            )


class SqlTransactionRepository(_SqlRepository):
    def upsert_many(
        self,
        account: Account,
        incoming: Sequence[IncomingTransaction],
        categorize: dict[str, CategoryId | None],
    ) -> int:
        latest = {item.external_id: item for item in incoming}
        with self._writing("a category is not in the account's household") as session:
            if _existing(session, AccountRow, account.id).household_id != account.household_id:
                raise LookupError(f"no such account in household {account.household_id}")
            query = select(TransactionRow).where(
                TransactionRow.account_id == account.id, TransactionRow.external_id.in_(latest)
            )
            stored = {row.external_id: row for row in session.scalars(query)}
            for external_id, item in latest.items():
                row = stored.get(external_id)
                if row is None:
                    row = TransactionRow(
                        household_id=account.household_id,
                        account_id=account.id,
                        external_id=external_id,
                        category_is_manual=False,
                    )
                    session.add(row)
                row.posted = item.posted
                row.amount = item.amount
                row.merchant = item.merchant
                row.description = item.description
                if external_id in categorize and not row.category_is_manual:
                    row.category_id = categorize[external_id]
        return len(latest)

    def remove_by_external_ids(self, account_id: AccountId, external_ids: Sequence[str]) -> int:
        with self._writing() as session:
            _existing(session, AccountRow, account_id)
            removed = session.scalars(
                delete(TransactionRow)
                .where(
                    TransactionRow.account_id == account_id,
                    TransactionRow.external_id.in_(external_ids),
                )
                .returning(TransactionRow.id)
            )
            return len(removed.all())

    def list_for_month(
        self, household_id: HouseholdId, month: YearMonth, owner: UserId | None = None
    ) -> list[Transaction]:
        last_day = calendar.monthrange(month.year, month.month)[1]
        query = (
            select(TransactionRow, AccountRow)
            .join(AccountRow, AccountRow.id == TransactionRow.account_id)
            .where(
                TransactionRow.household_id == household_id,
                TransactionRow.posted >= date(month.year, month.month, 1),
                TransactionRow.posted <= date(month.year, month.month, last_day),
            )
            .order_by(TransactionRow.posted, TransactionRow.id)
        )
        if owner is not None:
            query = query.where(AccountRow.owner_id == owner)
        with self._sessions() as session:
            return [
                Transaction(
                    id=row.id,
                    account_id=row.account_id,
                    owner_id=account.owner_id,
                    posted=row.posted,
                    amount=row.amount,
                    merchant=row.merchant,
                    description=row.description,
                    category_id=row.category_id,
                    external_id=row.external_id,
                    source=account.source,
                )
                for row, account in session.execute(query)
            ]

    def set_category(self, transaction_id: TransactionId, category_id: CategoryId | None) -> None:
        refused = f"category {category_id} is not in the transaction's household"
        with self._writing(refused) as session:
            row = _existing(session, TransactionRow, transaction_id)
            row.category_id = category_id
            row.category_is_manual = True

    def get_cursor(self, account_id: AccountId) -> str | None:
        with self._sessions() as session:
            return _existing(session, AccountRow, account_id).sync_cursor

    def set_cursor(self, account_id: AccountId, cursor: str) -> None:
        with self._writing() as session:
            _existing(session, AccountRow, account_id).sync_cursor = cursor
