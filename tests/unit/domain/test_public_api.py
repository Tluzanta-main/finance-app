"""T03 open #1: the public surface of the money-path modules is recorded here, not in prose.

PLANNED is the planned signatures. ADDED is everything since, with the ticket that added it.
This file is the record a fresh clone can check.
A failure here means: record the change here.
"""

import inspect
import types
from collections.abc import Callable
from typing import Any, cast

from finance_app.domain import budget, money, projection
from finance_app.domain.tax import engine

MODULES = [money, engine, budget, projection]

PLANNED = {
    "money.Money": "(cents: int)",
    "money.Money.from_decimal": "(amount: Decimal) -> Money",
    "money.Money.to_decimal": "(self) -> Decimal",
    "money.Money.scale": "(self, rate: Decimal) -> Money",
    "money.Money.monthly": "(self) -> Money",
    "money.ZERO": "Money",
    "engine.PersonTaxInput": "(user_id: UserId, gross_annual: Money, state: str, "
    "retirement_pct: Decimal, retirement_type: RetirementType)",
    "engine.TaxBreakdown": "(gross: Money, retirement: Money, federal: Money, state: Money, "
    "social_security: Money, medicare: Money, additional_medicare: Money, net: Money)",
    "engine.TaxBreakdown.monthly": "(self) -> TaxBreakdown",
    "engine.HouseholdTaxResult": "(filing_status: FilingStatus, "
    "per_person: Mapping[UserId, TaxBreakdown], combined: TaxBreakdown)",
    "engine.progressive_tax": "(taxable: Money, brackets: Sequence[Bracket]) -> Money",
    "engine.retirement_contribution": "(gross: Money, pct: Decimal, limit: Money) -> Money",
    "engine.fica": "(gross: Money, rules: FicaRules, status: FilingStatus) "
    "-> tuple[Money, Money, Money]",
    "engine.compute_household_tax": "(people: Sequence[PersonTaxInput], status: FilingStatus, "
    "table: TaxYearTable) -> HouseholdTaxResult",
    "budget.CategoryActual": "(category_id: CategoryId, planned: Money, spent: Money)",
    "budget.CategoryActual.remaining": "property -> Money",
    "budget.budget_vs_actual": "(budgets: Sequence[Budget], transactions: Sequence[Transaction], "
    "month: YearMonth, owner: UserId | None = None) -> list[CategoryActual]",
    "projection.LeftoverProjection": "(net_monthly: Money, planned_monthly: Money, "
    "leftover_monthly: Money, leftover_yearly: Money, "
    "planned_by_category: Mapping[CategoryId, Money])",
    "projection.project_leftover": "(take_home: HouseholdTaxResult, budgets: Sequence[Budget]) "
    "-> LeftoverProjection",
}
ADDED = {
    # T03: splits a joint tax to the exact cent
    "money.Money.allocate": "(self, weights: Sequence[Money]) -> tuple[Money, ...]",
    # T03: household month = sum of the people's months. T04: its own type, so no ÷ 12 twice
    "engine.HouseholdTaxResult.monthly": "(self) -> MonthlyTakeHome",
    "engine.MonthlyTakeHome": "(filing_status: FilingStatus, "
    "per_person: Mapping[UserId, TaxBreakdown], combined: TaxBreakdown)",
    # T04: one household, one month, one budget per category, shared by both budget functions
    "budget.one_month_plan": "(budgets: Sequence[Budget]) -> dict[CategoryId, Money]",
}


def _signature(function: Callable[..., Any]) -> str:
    return str(inspect.signature(function)).replace("'", "").removesuffix(" -> None")


def public_api(module: types.ModuleType) -> dict[str, str]:
    """Every public name defined in `module` (and public members of its classes) -> signature."""
    short = module.__name__.rpartition(".")[2]
    found: dict[str, str] = {}
    for name, value in vars(module).items():
        if name.startswith("_") or getattr(value, "__module__", None) != module.__name__:
            continue
        if not callable(value):
            found[f"{short}.{name}"] = type(value).__name__
            continue
        found[f"{short}.{name}"] = _signature(value)
        if not isinstance(value, type):
            continue
        for member, raw in vars(cast(type[Any], value)).items():
            if member.startswith("_"):
                continue
            key = f"{short}.{name}.{member}"
            if isinstance(raw, property) and raw.fget is not None:
                found[key] = f"property -> {_signature(raw.fget).rpartition(' -> ')[2]}"
            elif isinstance(raw, types.FunctionType | classmethod | staticmethod):
                found[key] = _signature(getattr(value, member))
    return found


def test_the_public_api_is_the_recorded_one() -> None:
    actual = {name: sig for module in MODULES for name, sig in public_api(module).items()}
    assert actual == PLANNED | ADDED, "record it in this file"


def test_nothing_is_both_planned_and_added() -> None:
    assert PLANNED.keys() & ADDED.keys() == set()


def test_the_finder_sees_new_functions_methods_properties_and_constants() -> None:
    module = types.ModuleType("pkg.planted")
    source = (
        "class Thing:\n"
        "    def method(self, x: int) -> int: ...\n"
        "    @property\n"
        "    def size(self) -> int: ...\n"
        "    @staticmethod\n"
        "    def make() -> 'Thing': ...\n"
        "    def _hidden(self) -> None: ...\n"
        "def helper(a: str = 'x') -> str: ...\n"
        "def _private() -> None: ...\n"
        "ONE = Thing()\n"
    )
    exec(compile(source, "planted.py", "exec"), module.__dict__)
    assert public_api(module).keys() == {
        "planted.Thing",
        "planted.Thing.method",
        "planted.Thing.size",
        "planted.Thing.make",
        "planted.helper",
        "planted.ONE",
    }
