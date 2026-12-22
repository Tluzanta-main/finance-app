"""T04: values that would silently give a wrong budget can't be built."""

from typing import Any

import pytest

from finance_app.domain.models import Budget, CategoryId, HouseholdId, YearMonth
from finance_app.domain.money import ZERO, Money


@pytest.mark.parametrize("month", [0, 13, -1])
def test_a_month_outside_1_to_12_is_an_error_not_an_empty_month(month: int) -> None:
    with pytest.raises(ValueError, match="month"):
        YearMonth(2026, month)


@pytest.mark.parametrize("parts", [(2026, "1"), ("2026", 1), (2026, True)])
def test_year_and_month_must_be_ints(parts: tuple[Any, Any]) -> None:
    with pytest.raises(TypeError):
        YearMonth(*parts)


def test_every_real_month_is_allowed() -> None:
    assert [YearMonth(2026, m).month for m in range(1, 13)] == list(range(1, 13))


def test_a_planned_amount_must_be_money_and_not_negative() -> None:
    def budget(planned: Any) -> Budget:
        return Budget(HouseholdId(1), CategoryId(1), YearMonth(2026, 1), planned)

    assert budget(ZERO).planned == ZERO
    with pytest.raises(ValueError, match="planned"):  # would raise the leftover
        budget(Money(-1))
    with pytest.raises(TypeError, match="planned"):
        budget(1500)
