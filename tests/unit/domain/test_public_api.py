"""T03 open #1: the public surface of the money-path modules is recorded here, not in prose.

PLANNED is the planned signatures. ADDED is everything since, with the ticket that added it.
This file is the record a fresh clone can check.
A failure here means: record the change here.
"""

import ast
import importlib.util
import inspect
import types
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

from finance_app.domain import budget, money, projection
from finance_app.domain.tax import engine

MODULES = [money, engine, budget, projection]

PLANNED = {
    "money.Money": "(cents: int)",
    "money.Money.from_decimal": "(amount: Decimal) -> Money",
    "money.Money.to_decimal": "(self) -> Decimal",
    "money.Money.__add__": "(self, other: Money) -> Money",
    "money.Money.__sub__": "(self, other: Money) -> Money",
    "money.Money.__neg__": "(self) -> Money",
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


# Not something a caller uses: validation, and what Python 3.14 generates for annotations.
_NOT_API = {"__post_init__", "__annotate_func__"}


def _constants(source: str) -> set[str]:
    """Names assigned at the top level of a module, whatever the type of their value."""
    targets: list[ast.expr] = []
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign):
            targets += node.targets
        elif isinstance(node, ast.AnnAssign):
            targets.append(node.target)
    return {n.id for t in targets for n in ast.walk(t) if isinstance(n, ast.Name)}


def _is_written_in(function: object, file: str) -> bool:
    """False for the methods @dataclass generates."""
    return isinstance(function, types.FunctionType) and function.__code__.co_filename == file


def public_api(module: types.ModuleType) -> dict[str, str]:
    """Every public name defined in `module` -> signature (a constant -> its type).

    Includes the public members of its classes, and operators such as __add__.
    """
    assert module.__file__ is not None
    short = module.__name__.rpartition(".")[2]
    constants = _constants(Path(module.__file__).read_text(encoding="utf-8"))
    found: dict[str, str] = {}
    for name, value in vars(module).items():
        if name.startswith("_"):
            continue
        if name in constants:
            found[f"{short}.{name}"] = type(value).__name__
            continue
        if getattr(value, "__module__", None) != module.__name__ or not callable(value):
            continue
        found[f"{short}.{name}"] = _signature(value)
        if not isinstance(value, type):
            continue
        for member, raw in vars(cast(type[Any], value)).items():
            is_operator = member.startswith("__") and _is_written_in(raw, module.__file__)
            if member in _NOT_API or (member.startswith("_") and not is_operator):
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


def test_the_finder_sees_every_kind_of_public_name(tmp_path: Path) -> None:
    path = tmp_path / "planted.py"
    path.write_text(
        "from dataclasses import dataclass\n"
        "from decimal import Decimal\n"
        "@dataclass(frozen=True)\n"
        "class Thing:\n"
        "    size: int = 0\n"
        "    def __post_init__(self) -> None: ...\n"
        "    def __mul__(self, n: int) -> 'Thing': ...\n"
        "    def method(self, x: int) -> int: ...\n"
        "    @property\n"
        "    def area(self) -> int: ...\n"
        "    @staticmethod\n"
        "    def make() -> 'Thing': ...\n"
        "    def _hidden(self) -> None: ...\n"
        "def helper(a: str = 'x') -> str: ...\n"
        "def _private() -> None: ...\n"
        "ONE = Thing()\n"
        "COUNT = 12\n"  # T04 review: constants of imported or builtin types were missed
        "RATE: Decimal = Decimal(1)\n"
        "LOW, HIGH = 1, 2\n"
        "_SECRET = 3\n",
        encoding="utf-8",
    )
    spec = importlib.util.spec_from_file_location("planted", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert public_api(module).keys() == {
        "planted.Thing",
        "planted.Thing.__mul__",
        "planted.Thing.method",
        "planted.Thing.area",
        "planted.Thing.make",
        "planted.helper",
        "planted.ONE",
        "planted.COUNT",
        "planted.RATE",
        "planted.LOW",
        "planted.HIGH",
    }
