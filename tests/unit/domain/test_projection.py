"""T04: monthly take-home minus the planned budget.

The stand-in household on the real 2026 table is in tests/integration/test_leftover_2026.py.
"""

from collections.abc import Sequence
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from finance_app.domain.models import (
    Budget,
    CategoryId,
    FilingStatus,
    HouseholdId,
    UserId,
    YearMonth,
)
from finance_app.domain.money import ZERO, Money
from finance_app.domain.projection import project_leftover
from finance_app.domain.tax.engine import HouseholdTaxResult, MonthlyTakeHome, TaxBreakdown

HOME = HouseholdId(1)
RENT, GROCERIES = CategoryId(1), CategoryId(2)
MARCH = YearMonth(2026, 3)


def usd(dollars: int | str) -> Money:
    return Money.from_decimal(Decimal(dollars))


def plan(category: CategoryId, dollars: int | str, month: YearMonth = MARCH) -> Budget:
    return Budget(HOME, category, month, usd(dollars))


def household(*yearly: Money, status: FilingStatus = FilingStatus.SINGLE) -> HouseholdTaxResult:
    """People who take home their whole gross, so the net is easy to follow by hand."""

    def untaxed(gross: Money) -> TaxBreakdown:
        return TaxBreakdown(gross, ZERO, ZERO, ZERO, ZERO, ZERO, ZERO, gross)

    return HouseholdTaxResult(
        status,
        {UserId(i): untaxed(gross) for i, gross in enumerate(yearly, start=1)},
        untaxed(sum(yearly, ZERO)),
    )


def test_leftover_by_hand() -> None:
    # 60,000 + 36,000 = 96,000 a year -> 8,000 a month; 1,500 + 800.25 planned.
    result = project_leftover(
        household(usd(60_000), usd(36_000)), [plan(RENT, 1_500), plan(GROCERIES, "800.25")]
    )
    assert result.net_monthly == usd(8_000)
    assert result.planned_monthly == usd("2300.25")
    assert result.leftover_monthly == usd("5699.75")
    assert result.leftover_yearly == usd(68_397)  # 5,699.75 x 12
    assert dict(result.planned_by_category) == {RENT: usd(1_500), GROCERIES: usd("800.25")}


def test_no_budgets_leaves_the_whole_take_home() -> None:
    result = project_leftover(household(usd(12_000)), [])
    assert (result.planned_monthly, result.leftover_monthly) == (ZERO, usd(1_000))
    assert dict(result.planned_by_category) == {}


def test_planning_more_than_the_take_home_is_a_negative_leftover() -> None:
    result = project_leftover(household(usd(12_000)), [plan(RENT, "1200.50")])
    assert (result.leftover_monthly, result.leftover_yearly) == (usd("-200.50"), usd(-2_406))


@pytest.mark.parametrize("status", list(FilingStatus))  # T04 review: not just single
def test_net_is_the_sum_of_each_persons_month_not_a_twelfth_of_the_combined_year(
    status: FilingStatus,
) -> None:
    # T03 open #2. Each: 12,000.06 / 12 = 1,000.005 -> 1,000.01, so 2,000.02 together.
    # combined.monthly() would give 24,000.12 / 12 = 2,000.01.
    take_home = household(usd("12000.06"), usd("12000.06"), status=status)
    assert take_home.combined.monthly().net == usd("2000.01")
    assert project_leftover(take_home, []).net_monthly == usd("2000.02")


def test_yearly_is_twelve_of_the_months_shown() -> None:
    # 1,000.01 x 12 = 12,000.12, not the exact 12,000.06: the yearly figure matches the screen.
    result = project_leftover(household(usd("12000.06")), [])
    assert result.leftover_yearly == usd("12000.12")


def test_a_monthly_result_cannot_be_divided_by_twelve_again() -> None:
    # T03 open #2: monthly() returned the same type as the yearly result, so ÷ 144 type-checked.
    month = household(usd(12_000)).monthly()
    assert type(month) is MonthlyTakeHome
    with pytest.raises(AttributeError):
        month.monthly()  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
    with pytest.raises(AttributeError):
        project_leftover(month, [])  # pyright: ignore[reportArgumentType]


def test_budgets_from_two_months_are_an_error_not_a_double_plan() -> None:
    with pytest.raises(ValueError, match="month"):
        project_leftover(
            household(usd(12_000)), [plan(RENT, 100), plan(RENT, 100, YearMonth(2026, 4))]
        )


def test_budgets_from_two_households_are_an_error() -> None:
    # T04 review: checked through project_leftover too, not only in one_month_plan
    other = Budget(HouseholdId(2), GROCERIES, MARCH, usd(50))
    with pytest.raises(ValueError, match="household"):
        project_leftover(household(usd(12_000)), [plan(RENT, 100), other])


def test_two_budgets_for_one_category_are_an_error() -> None:
    with pytest.raises(ValueError, match="category"):
        project_leftover(household(usd(12_000)), [plan(RENT, 100), plan(RENT, 100)])


def test_a_one_shot_iterator_of_budgets_is_counted() -> None:
    budgets = iter([plan(RENT, 100), plan(GROCERIES, 50)])
    result = project_leftover(household(usd(12_000)), budgets)  # pyright: ignore[reportArgumentType]
    assert (result.planned_monthly, result.leftover_monthly) == (usd(150), usd(850))


def test_planned_by_category_is_read_only() -> None:
    result = project_leftover(household(usd(12_000)), [plan(RENT, 100)])
    with pytest.raises(TypeError):
        result.planned_by_category[RENT] = ZERO  # pyright: ignore[reportIndexIssue]


cents_st = st.integers(min_value=0, max_value=10**9)


def _budgets(planned: Sequence[int]) -> list[Budget]:
    return [Budget(HOME, CategoryId(i), MARCH, Money(c)) for i, c in enumerate(planned, start=1)]


@given(
    st.lists(cents_st, min_size=1, max_size=2),
    st.lists(cents_st, max_size=8),
    st.sampled_from(list(FilingStatus)),
)
def test_the_projection_adds_up(
    yearly: list[int], planned: list[int], status: FilingStatus
) -> None:
    take_home = household(*map(Money, yearly), status=status)
    result = project_leftover(take_home, _budgets(planned))
    people = take_home.monthly().per_person.values()
    assert result.net_monthly.cents == sum(b.net.cents for b in people)
    assert result.planned_monthly.cents == sum(planned)
    assert [m.cents for m in result.planned_by_category.values()] == planned
    assert result.leftover_monthly.cents == result.net_monthly.cents - sum(planned)
    assert result.leftover_yearly.cents == result.leftover_monthly.cents * 12
