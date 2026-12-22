"""What's left after taxes, 401k, and planned expenses."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType

from finance_app.domain.budget import one_month_plan
from finance_app.domain.models import Budget, CategoryId
from finance_app.domain.money import ZERO, Money
from finance_app.domain.tax.engine import HouseholdTaxResult

_MONTHS_PER_YEAR = Decimal(12)


@dataclass(frozen=True, slots=True)
class LeftoverProjection:
    net_monthly: Money
    planned_monthly: Money
    leftover_monthly: Money
    leftover_yearly: Money
    planned_by_category: Mapping[CategoryId, Money]


def project_leftover(
    take_home: HouseholdTaxResult, budgets: Sequence[Budget]
) -> LeftoverProjection:
    """Combined monthly take-home minus one month of planned budgets; yearly = monthly x 12.

    `take_home` is the yearly result. The net is its `monthly().combined.net`, the sum of the
    people's monthly nets, so it matches the per-person columns; `combined.monthly()` can be a
    cent off. Yearly is 12 of those months, so it can be a few cents off the exact year.

    Raises ValueError unless `budgets` are one household's plan for one month.
    """
    plan = one_month_plan(budgets)
    net = take_home.monthly().combined.net
    planned = sum(plan.values(), ZERO)
    leftover = net - planned
    return LeftoverProjection(
        net_monthly=net,
        planned_monthly=planned,
        leftover_monthly=leftover,
        leftover_yearly=leftover.scale(_MONTHS_PER_YEAR),
        planned_by_category=MappingProxyType(plan),
    )
