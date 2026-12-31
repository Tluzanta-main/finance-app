"""ORM tables. A change here needs a new Alembic revision (a test compares the two).

Rows that point at each other carry `household_id` in the foreign key too, so the database itself
refuses to join one household's account, category or person to another's data.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import ClassVar

from sqlalchemy import (
    BigInteger,
    Dialect,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    String,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from finance_app.domain.models import (
    AccountId,
    CategoryId,
    CategoryKind,
    FilingStatus,
    HouseholdId,
    RetirementType,
    SourceKind,
    TransactionId,
    UserId,
)
from finance_app.domain.money import Money


class MoneyCents(TypeDecorator[Money]):
    """Money as whole cents (ADR-0003)."""

    impl = BigInteger
    cache_ok = True

    def process_bind_param(self, value: Money | None, dialect: Dialect) -> int | None:
        return None if value is None else value.cents

    def process_result_value(self, value: int | None, dialect: Dialect) -> Money | None:
        return None if value is None else Money(value)


class ExactDecimal(TypeDecorator[Decimal]):
    """A rate as text. SQLite has no decimal type and would store it as a float."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value: Decimal | None, dialect: Dialect) -> str | None:
        return None if value is None else str(value)

    def process_result_value(self, value: str | None, dialect: Dialect) -> Decimal | None:
        return None if value is None else Decimal(value)


def _values(kind: type[StrEnum]) -> list[str]:
    return [member.value for member in kind]


def _by_value(kind: type[StrEnum]) -> Enum:
    """Stores "married_joint", not the Python name MARRIED_JOINT."""
    return Enum(kind, native_enum=False, length=20, values_callable=_values)


class Base(DeclarativeBase):
    # Named constraints: Alembic can't change an unnamed one on SQLite.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map: ClassVar = {
        HouseholdId: Integer,
        UserId: Integer,
        AccountId: Integer,
        CategoryId: Integer,
        TransactionId: Integer,
        Money: MoneyCents,
        Decimal: ExactDecimal,
        FilingStatus: _by_value(FilingStatus),
        RetirementType: _by_value(RetirementType),
        SourceKind: _by_value(SourceKind),
        CategoryKind: _by_value(CategoryKind),
    }


class HouseholdRow(Base):
    __tablename__ = "households"

    id: Mapped[HouseholdId] = mapped_column(primary_key=True)
    name: Mapped[str]
    filing_status: Mapped[FilingStatus]


class UserRow(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("id", "household_id"),)

    id: Mapped[UserId] = mapped_column(primary_key=True)
    household_id: Mapped[HouseholdId] = mapped_column(ForeignKey("households.id"))
    username: Mapped[str] = mapped_column(unique=True)
    display_name: Mapped[str]
    password_hash: Mapped[str]


class IncomeProfileRow(Base):
    __tablename__ = "income_profiles"

    user_id: Mapped[UserId] = mapped_column(ForeignKey("users.id"), primary_key=True)
    tax_year: Mapped[int] = mapped_column(primary_key=True)
    gross_annual: Mapped[Money]
    state: Mapped[str]
    retirement_pct: Mapped[Decimal]
    retirement_type: Mapped[RetirementType]


class AccountRow(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        ForeignKeyConstraint(["owner_id", "household_id"], ["users.id", "users.household_id"]),
        UniqueConstraint("id", "household_id"),
        UniqueConstraint("household_id", "source", "external_ref"),
    )

    id: Mapped[AccountId] = mapped_column(primary_key=True)
    household_id: Mapped[HouseholdId] = mapped_column(ForeignKey("households.id"))
    owner_id: Mapped[UserId]
    name: Mapped[str]
    source: Mapped[SourceKind]
    external_ref: Mapped[str]
    encrypted_access_token: Mapped[bytes]
    sync_cursor: Mapped[str | None]


class CategoryRow(Base):
    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint("id", "household_id"),
        UniqueConstraint("household_id", "name"),
    )

    id: Mapped[CategoryId] = mapped_column(primary_key=True)
    household_id: Mapped[HouseholdId] = mapped_column(ForeignKey("households.id"))
    name: Mapped[str]
    kind: Mapped[CategoryKind]


class BudgetRow(Base):
    __tablename__ = "budgets"
    __table_args__ = (
        ForeignKeyConstraint(
            ["category_id", "household_id"], ["categories.id", "categories.household_id"]
        ),
    )

    household_id: Mapped[HouseholdId] = mapped_column(primary_key=True)
    category_id: Mapped[CategoryId] = mapped_column(primary_key=True)
    year: Mapped[int] = mapped_column(primary_key=True)
    month: Mapped[int] = mapped_column(primary_key=True)
    planned: Mapped[Money]


class TransactionRow(Base):
    """The owner and the source are the account's, so they are read from there, not copied here."""

    __tablename__ = "transactions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["account_id", "household_id"], ["accounts.id", "accounts.household_id"]
        ),
        ForeignKeyConstraint(
            ["category_id", "household_id"], ["categories.id", "categories.household_id"]
        ),
        UniqueConstraint("account_id", "external_id"),
        Index(None, "household_id", "posted"),
    )

    id: Mapped[TransactionId] = mapped_column(primary_key=True)
    household_id: Mapped[HouseholdId]
    account_id: Mapped[AccountId]
    posted: Mapped[date]
    amount: Mapped[Money]
    merchant: Mapped[str]
    description: Mapped[str]
    category_id: Mapped[CategoryId | None]
    category_is_manual: Mapped[bool]  # a person chose it, so a sync must not change it
    external_id: Mapped[str]
