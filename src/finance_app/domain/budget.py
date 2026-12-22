"""Budget vs actual spending for one month."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from finance_app.domain.models import Budget, CategoryId, Transaction, UserId, YearMonth
from finance_app.domain.money import Money


@dataclass(frozen=True, slots=True)
class CategoryActual:
    category_id: CategoryId
    planned: Money
    spent: Money

    @property
    def remaining(self) -> Money:
        """planned - spent (negative = over budget)."""
        raise NotImplementedError("T04")


def one_month_plan(budgets: Sequence[Budget]) -> dict[CategoryId, Money]:
    """Planned amount per category, for one household and one month."""
    raise NotImplementedError("T04")


def budget_vs_actual(
    budgets: Sequence[Budget],
    transactions: Sequence[Transaction],
    month: YearMonth,
    owner: UserId | None = None,
) -> list[CategoryActual]:
    """One row per budgeted category for `month`; `owner` filters spending to one person."""
    raise NotImplementedError("T04")
