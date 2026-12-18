"""Budgets, monthly summaries, and the leftover projection."""

from __future__ import annotations

from finance_app.domain.budget import CategoryActual
from finance_app.domain.models import Budget, HouseholdId, UserId, YearMonth
from finance_app.domain.ports import (
    BudgetRepository,
    HouseholdRepository,
    IncomeProfileRepository,
    TaxTableProvider,
    TransactionRepository,
)
from finance_app.domain.projection import LeftoverProjection


def set_budget(budget: Budget, *, budgets: BudgetRepository) -> None:
    raise NotImplementedError("T07")


def copy_budgets(
    household_id: HouseholdId, src: YearMonth, dst: YearMonth, *, budgets: BudgetRepository
) -> int:
    """Copy every budget from `src` to `dst`; returns how many were copied."""
    raise NotImplementedError("T07")


def monthly_summary(
    household_id: HouseholdId,
    month: YearMonth,
    owner: UserId | None,
    *,
    budgets: BudgetRepository,
    transactions: TransactionRepository,
) -> list[CategoryActual]:
    raise NotImplementedError("T10")


def leftover(
    household_id: HouseholdId,
    month: YearMonth,
    *,
    households: HouseholdRepository,
    profiles: IncomeProfileRepository,
    tax_tables: TaxTableProvider,
    budgets: BudgetRepository,
) -> LeftoverProjection:
    raise NotImplementedError("T10")
