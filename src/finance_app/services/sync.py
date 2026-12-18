"""Pull new, changed, and removed transactions from each account's source."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from finance_app.domain.models import AccountId, HouseholdId, SourceKind
from finance_app.domain.ports import (
    AccountRepository,
    CategoryRepository,
    TransactionRepository,
    TransactionSource,
)


@dataclass(frozen=True, slots=True)
class SyncResult:
    added: int
    modified: int
    removed: int


def sync_account(
    account_id: AccountId,
    *,
    accounts: AccountRepository,
    transactions: TransactionRepository,
    sources: Mapping[SourceKind, TransactionSource],
    categories: CategoryRepository,
) -> SyncResult:
    """Fetch from the stored cursor, upsert by external_id, delete removed, save next cursor."""
    raise NotImplementedError("T09")


def sync_household(
    household_id: HouseholdId,
    *,
    accounts: AccountRepository,
    transactions: TransactionRepository,
    sources: Mapping[SourceKind, TransactionSource],
    categories: CategoryRepository,
) -> SyncResult:
    raise NotImplementedError("T09")
