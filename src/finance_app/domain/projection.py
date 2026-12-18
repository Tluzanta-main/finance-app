"""What's left after taxes, 401k, and planned expenses."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from finance_app.domain.models import Budget, CategoryId
from finance_app.domain.money import Money
from finance_app.domain.tax.engine import HouseholdTaxResult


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
    """Combined monthly take-home minus one month of planned budgets; yearly = monthly x 12."""
    raise NotImplementedError("T04")
