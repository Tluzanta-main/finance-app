"""Budget vs actual spending for one month."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from finance_app.domain.models import Budget, CategoryId, Transaction, UserId, YearMonth
from finance_app.domain.money import ZERO, Money


@dataclass(frozen=True, slots=True)
class CategoryActual:
    category_id: CategoryId
    planned: Money
    spent: Money

    @property
    def remaining(self) -> Money:
        """planned - spent (negative = over budget)."""
        return self.planned - self.spent


def one_month_plan(budgets: Sequence[Budget]) -> dict[CategoryId, Money]:
    """Planned amount per category, in the order given.

    Raises ValueError unless the budgets are for one household and one month, with one budget per
    category; anything else would silently count a plan twice.
    """
    budgets = tuple(budgets)  # read once: a one-shot iterator must not be used up by the checks
    if len({b.household_id for b in budgets}) > 1:
        raise ValueError("budgets must all belong to one household")
    if len({b.month for b in budgets}) > 1:
        raise ValueError("budgets must all be for one month")
    plan = {b.category_id: b.planned for b in budgets}
    if len(plan) != len(budgets):
        raise ValueError("each category can have only one budget a month")
    return plan


def budget_vs_actual(
    budgets: Sequence[Budget],
    transactions: Sequence[Transaction],
    month: YearMonth,
    owner: UserId | None = None,
) -> list[CategoryActual]:
    """One row per budgeted category for `month`; `owner` filters spending to one person.

    The plan is the household's, so `planned` is the same whoever `owner` is. Refunds (negative
    amounts) lower `spent`. Spending that is uncategorized, or in a category with no budget this
    month, is in no row: the rows' total is not all of the month's spending.
    """
    plan = one_month_plan([b for b in budgets if b.month == month])
    spent = dict.fromkeys(plan, ZERO)
    for t in transactions:
        if (
            t.category_id is not None
            and t.category_id in spent
            and YearMonth(t.posted.year, t.posted.month) == month
            and (owner is None or t.owner_id == owner)
        ):
            spent[t.category_id] += t.amount
    return [
        CategoryActual(category, planned, spent[category]) for category, planned in plan.items()
    ]
