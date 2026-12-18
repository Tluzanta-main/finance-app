"""The bundle of ports that main.py builds and the UI passes into services."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from finance_app.domain.models import SourceKind
from finance_app.domain.ports import (
    AccountRepository,
    BankLinkGateway,
    BudgetRepository,
    CategoryRepository,
    HouseholdRepository,
    IncomeProfileRepository,
    PasswordHasher,
    TaxTableProvider,
    TokenCipher,
    TransactionRepository,
    TransactionSource,
    UserRepository,
)


@dataclass(frozen=True, slots=True)
class AppServices:
    households: HouseholdRepository
    users: UserRepository
    profiles: IncomeProfileRepository
    accounts: AccountRepository
    categories: CategoryRepository
    budgets: BudgetRepository
    transactions: TransactionRepository
    tax_tables: TaxTableProvider
    hasher: PasswordHasher
    cipher: TokenCipher
    bank_link: BankLinkGateway
    sources: Mapping[SourceKind, TransactionSource]
