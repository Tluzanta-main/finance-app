"""T04: the leftover for the stand-in household on the real tax_tables/2026.toml.

Same people as test_take_home_2026.py ($85,000 at 11% Roth, $62,000 at 6% Roth), so the net
comes from T03's hand-worked monthly table. The budget is made up:
1,500 + 250 + 450 + 60 + 800 + 400 = 3,460. The arithmetic for each case is next to it below.
"""

from decimal import Decimal
from pathlib import Path

import pytest

from finance_app.adapters.tax_tables import TomlTaxTableProvider
from finance_app.domain.models import (
    DEFAULT_CATEGORIES,
    Budget,
    CategoryId,
    FilingStatus,
    HouseholdId,
    RetirementType,
    UserId,
    YearMonth,
)
from finance_app.domain.money import Money
from finance_app.domain.projection import project_leftover
from finance_app.domain.tax.engine import HouseholdTaxResult, PersonTaxInput, compute_household_tax
from finance_app.domain.tax.tables import TaxYearTable

TABLES = Path(__file__).resolve().parents[2] / "tax_tables"
PLANNED = {
    "Rent": 1_500,
    "Utilities": 250,
    "Car": 450,
    "Subscriptions": 60,
    "Groceries": 800,
    "Miscellaneous": 400,
}


def usd(dollars: str | int) -> Money:
    return Money.from_decimal(Decimal(dollars))


BUDGETS = [
    Budget(HouseholdId(1), CategoryId(i), YearMonth(2026, 1), usd(PLANNED[name]))
    for i, (name, _) in enumerate(DEFAULT_CATEGORIES, start=1)
]


@pytest.fixture(scope="module")
def t2026() -> TaxYearTable:
    return TomlTaxTableProvider(TABLES).for_year(2026)


def take_home(
    mine: str, partners: str, status: FilingStatus, table: TaxYearTable
) -> HouseholdTaxResult:
    roth = RetirementType.ROTH
    people = [
        PersonTaxInput(UserId(1), usd(mine), "OK", Decimal("0.11"), roth),
        PersonTaxInput(UserId(2), usd(partners), "OK", Decimal("0.06"), roth),
    ]
    return compute_household_tax(people, status, table)


@pytest.mark.parametrize(
    ("status", "net", "leftover", "yearly"),
    [
        # 8,502.54 - 3,460 = 5,042.54; x 12 = 60,510.48
        (FilingStatus.SINGLE, "8502.54", "5042.54", "60510.48"),
        # 8,540.04 - 3,460 = 5,080.04; x 12 = 60,960.48
        (FilingStatus.MARRIED_JOINT, "8540.04", "5080.04", "60960.48"),
    ],
)
def test_scenario_leftover(
    status: FilingStatus, net: str, leftover: str, yearly: str, t2026: TaxYearTable
) -> None:
    result = project_leftover(take_home("85000", "62000", status, t2026), BUDGETS)
    assert result.net_monthly == usd(net)
    assert result.planned_monthly == usd(3_460)
    assert result.leftover_monthly == usd(leftover)
    assert result.leftover_yearly == usd(yearly)


def test_six_cents_more_each_still_matches_the_two_peoples_months(t2026: TaxYearTable) -> None:
    # The stand-in salaries give the same net either way, so they can't tell monthly() from
    # combined.monthly(). T03 review's example can: 85,000.06 + 62,000.06, single.
    household = take_home("85000.06", "62000.06", FilingStatus.SINGLE, t2026)
    people = [b.monthly().net for b in household.per_person.values()]
    net = project_leftover(household, BUDGETS).net_monthly
    assert net == people[0] + people[1]
    assert net != household.combined.monthly().net
