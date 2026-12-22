"""T04: budget vs actual for one month."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from finance_app.domain.budget import CategoryActual, budget_vs_actual, one_month_plan
from finance_app.domain.models import (
    AccountId,
    Budget,
    CategoryId,
    HouseholdId,
    SourceKind,
    Transaction,
    TransactionId,
    UserId,
    YearMonth,
)
from finance_app.domain.money import ZERO, Money

HOME = HouseholdId(1)
RENT, GROCERIES, CAR, FUN = CategoryId(1), CategoryId(2), CategoryId(3), CategoryId(4)
ME, PARTNER = UserId(1), UserId(2)
MARCH = YearMonth(2026, 3)


def usd(dollars: int | str) -> Money:
    return Money.from_decimal(Decimal(dollars))


def plan(
    category: CategoryId,
    dollars: int | str,
    month: YearMonth = MARCH,
    household: HouseholdId = HOME,
) -> Budget:
    return Budget(household, category, month, usd(dollars))


def spend(
    category: CategoryId | None,
    dollars: int | str,
    owner: UserId = ME,
    posted: date = date(2026, 3, 15),
) -> Transaction:
    return Transaction(
        id=TransactionId(1),
        account_id=AccountId(1),
        owner_id=owner,
        posted=posted,
        amount=usd(dollars),
        merchant="Shop",
        description="",
        category_id=category,
        external_id="x",
        source=SourceKind.PLAID,
    )


def row(category: CategoryId, planned: int | str, spent: int | str) -> CategoryActual:
    return CategoryActual(category, usd(planned), usd(spent))


# --- CategoryActual ----------------------------------------------------------------------


def test_remaining_is_planned_minus_spent() -> None:
    assert row(GROCERIES, 800, "612.35").remaining == usd("187.65")
    assert row(GROCERIES, 800, 800).remaining == ZERO


def test_over_budget_is_a_negative_remaining() -> None:
    assert row(GROCERIES, 800, "850.10").remaining == usd("-50.10")


# --- budget_vs_actual ----------------------------------------------------------------------


def test_one_row_per_budgeted_category_in_the_order_given() -> None:
    rows = budget_vs_actual(
        [plan(GROCERIES, 800), plan(RENT, 1_500)],
        [spend(RENT, 1_500), spend(GROCERIES, "120.40"), spend(GROCERIES, "79.65")],
        MARCH,
    )
    assert rows == [row(GROCERIES, 800, "200.05"), row(RENT, 1_500, 1_500)]


def test_no_budgets_means_no_rows() -> None:
    assert budget_vs_actual([], [spend(RENT, 1_500)], MARCH) == []


def test_a_month_without_transactions_has_nothing_spent() -> None:
    assert budget_vs_actual([plan(RENT, 1_500)], [], MARCH) == [row(RENT, 1_500, 0)]


def test_spending_over_the_budget() -> None:
    [groceries] = budget_vs_actual(
        [plan(GROCERIES, 100)], [spend(GROCERIES, 60), spend(GROCERIES, 60)], MARCH
    )
    assert groceries.remaining == usd(-20)


def test_a_zero_budget_still_gets_a_row() -> None:
    rows = budget_vs_actual([plan(CAR, 0)], [spend(CAR, 45)], MARCH)
    assert rows == [row(CAR, 0, 45)]


def test_refunds_lower_what_was_spent_even_below_zero() -> None:
    [groceries] = budget_vs_actual(
        [plan(GROCERIES, 100)], [spend(GROCERIES, 30), spend(GROCERIES, "-12.50")], MARCH
    )
    assert groceries.spent == usd("17.50")
    [only_refund] = budget_vs_actual([plan(GROCERIES, 100)], [spend(GROCERIES, -20)], MARCH)
    assert (only_refund.spent, only_refund.remaining) == (usd(-20), usd(120))


def test_uncategorized_and_unbudgeted_spending_is_in_no_row() -> None:
    rows = budget_vs_actual([plan(RENT, 1_500)], [spend(None, 40), spend(CAR, 300)], MARCH)
    assert rows == [row(RENT, 1_500, 0)]


def test_only_the_month_asked_for_counts() -> None:
    budgets = [
        plan(RENT, 1_400, YearMonth(2026, 2)),
        plan(RENT, 1_500),
        plan(CAR, 450, YearMonth(2025, 3)),  # T04 review: same month, other year
    ]
    transactions = [
        spend(RENT, 1, posted=date(2026, 2, 28)),
        spend(RENT, 10, posted=date(2026, 3, 1)),
        spend(RENT, 100, posted=date(2026, 3, 31)),
        spend(RENT, 1_000, posted=date(2026, 4, 1)),
        spend(RENT, 10_000, posted=date(2025, 3, 15)),  # same month, other year
    ]
    assert budget_vs_actual(budgets, transactions, MARCH) == [row(RENT, 1_500, 110)]


def test_the_person_filter_changes_spending_but_not_the_household_plan() -> None:
    budgets = [plan(GROCERIES, 800)]
    transactions = [spend(GROCERIES, 200, ME), spend(GROCERIES, 50, PARTNER)]
    assert budget_vs_actual(budgets, transactions, MARCH, ME) == [row(GROCERIES, 800, 200)]
    assert budget_vs_actual(budgets, transactions, MARCH, PARTNER) == [row(GROCERIES, 800, 50)]
    assert budget_vs_actual(budgets, transactions, MARCH) == [row(GROCERIES, 800, 250)]
    assert budget_vs_actual(budgets, transactions, MARCH, UserId(9)) == [row(GROCERIES, 800, 0)]


def test_user_id_zero_is_a_person_not_no_filter() -> None:
    transactions = [spend(RENT, 5, UserId(0)), spend(RENT, 7, ME)]
    assert budget_vs_actual([plan(RENT, 10)], transactions, MARCH, UserId(0)) == [row(RENT, 10, 5)]


def test_one_shot_iterators_are_counted_not_silently_dropped() -> None:
    rows = budget_vs_actual(
        iter([plan(RENT, 10), plan(CAR, 5)]),  # pyright: ignore[reportArgumentType]
        iter([spend(RENT, 1), spend(CAR, 2)]),  # pyright: ignore[reportArgumentType]
        MARCH,
    )
    assert rows == [row(RENT, 10, 1), row(CAR, 5, 2)]


# --- one_month_plan: inputs that would silently double or mix up a plan --------------------


def test_one_month_plan_maps_each_category_to_its_amount() -> None:
    assert one_month_plan([plan(RENT, 1_500), plan(CAR, 0)]) == {RENT: usd(1_500), CAR: ZERO}
    assert one_month_plan([]) == {}


@pytest.mark.parametrize(
    ("budgets", "message"),
    [
        ([plan(RENT, 1), plan(RENT, 1)], "category"),
        ([plan(RENT, 1), plan(CAR, 1), plan(RENT, 2)], "category"),  # not side by side
        ([plan(RENT, 1), plan(CAR, 1, YearMonth(2026, 4))], "month"),
        ([plan(RENT, 1), plan(CAR, 1, YearMonth(2025, 3))], "month"),  # same month, other year
        ([plan(RENT, 1), plan(CAR, 1, household=HouseholdId(2))], "household"),
    ],
)
def test_a_plan_is_one_household_one_month_one_budget_per_category(
    budgets: list[Budget], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        one_month_plan(budgets)


def test_budget_vs_actual_checks_its_month_the_same_way() -> None:
    with pytest.raises(ValueError, match="category"):
        budget_vs_actual([plan(RENT, 1), plan(RENT, 2)], [], MARCH)
    with pytest.raises(ValueError, match="household"):
        budget_vs_actual([plan(RENT, 1), plan(CAR, 1, household=HouseholdId(2))], [], MARCH)


# --- properties ------------------------------------------------------------------------------


def _cents(category: CategoryId | None, cents: int, owner: UserId, posted: date) -> Transaction:
    return replace(spend(category, 0, owner, posted), amount=Money(cents))


transaction_st = st.builds(
    _cents,
    st.sampled_from([RENT, GROCERIES, CAR, FUN, None]),
    st.integers(min_value=-(10**7), max_value=10**7),
    st.sampled_from([ME, PARTNER]),
    st.dates(date(2026, 2, 20), date(2026, 4, 10))
    | st.sampled_from([date(2025, 3, 15), date(2027, 3, 15)]),
)
transactions_st = st.lists(transaction_st, max_size=30)
BUDGETS = [plan(RENT, 1_500), plan(GROCERIES, 800), plan(FUN, 0)]  # CAR is not budgeted


def _spent(rows: Sequence[CategoryActual]) -> list[int]:
    return [r.spent.cents for r in rows]


@given(transactions_st, st.sampled_from([None, ME, PARTNER]))
def test_spent_matches_a_plain_filter_and_sum(
    transactions: list[Transaction], owner: UserId | None
) -> None:
    expected = [
        sum(
            t.amount.cents
            for t in transactions
            if t.category_id == category
            and t.posted.isoformat().startswith("2026-03-")
            and t.owner_id in ([ME, PARTNER] if owner is None else [owner])
        )
        for category in (RENT, GROCERIES, FUN)
    ]
    assert _spent(budget_vs_actual(BUDGETS, transactions, MARCH, owner)) == expected


@given(transactions_st)
def test_the_two_people_add_up_to_the_household(transactions: list[Transaction]) -> None:
    mine = _spent(budget_vs_actual(BUDGETS, transactions, MARCH, ME))
    theirs = _spent(budget_vs_actual(BUDGETS, transactions, MARCH, PARTNER))
    both = _spent(budget_vs_actual(BUDGETS, transactions, MARCH))
    assert [a + b for a, b in zip(mine, theirs, strict=True)] == both


@given(transactions_st)
def test_the_order_of_transactions_does_not_matter(transactions: list[Transaction]) -> None:
    assert budget_vs_actual(BUDGETS, transactions[::-1], MARCH) == budget_vs_actual(
        BUDGETS, transactions, MARCH
    )
