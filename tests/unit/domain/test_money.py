"""T01: Money is integer cents; every conversion rounds ROUND_HALF_UP to the cent (ADR-0003)."""

import dataclasses
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from finance_app.domain.money import ZERO, Money

D = Decimal


def _reference_cents(dollars: Decimal) -> int:
    """Independent oracle: plain Decimal quantize with ROUND_HALF_UP, at high precision."""
    with localcontext() as ctx:
        ctx.prec = 100
        return int((dollars * 100).quantize(D(1), rounding=ROUND_HALF_UP))


# --- construction -----------------------------------------------------------------


def test_zero_is_zero_cents() -> None:
    assert Money(0) == ZERO
    assert ZERO.cents == 0


@pytest.mark.parametrize("bad", [1.5, 1.0, True, D("1"), "100"])
def test_cents_must_be_a_plain_int(bad: Any) -> None:
    with pytest.raises(TypeError):
        Money(bad)


def test_money_is_immutable_and_hashable() -> None:
    m = Money(150)
    with pytest.raises(dataclasses.FrozenInstanceError):
        m.cents = 200  # pyright: ignore[reportAttributeAccessIssue]
    assert {Money(150), Money(150), Money(1)} == {Money(150), Money(1)}


# --- from_decimal -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("dollars", "cents"),
    [
        (D("0"), 0),
        (D("0.00"), 0),
        (D("1.50"), 150),
        (D("5"), 500),
        (D("1E+3"), 100_000),
        (D("-12.34"), -1234),
        # rounding at .005: half goes up (away from zero)
        (D("1.005"), 101),
        (D("1.004"), 100),
        (D("1.0049999999"), 100),
        (D("0.125"), 13),
        (D("0.005"), 1),
        (D("0.0049"), 0),
        # negatives round half away from zero, mirroring positives
        (D("-1.005"), -101),
        (D("-1.004"), -100),
        (D("-0.005"), -1),
        (D("-0.004"), 0),
        # very large salaries stay exact
        (D("1000000000000.00"), 100_000_000_000_000),
        (D("123456789012345678901234567890.125"), 12345678901234567890123456789013),
    ],
)
def test_from_decimal_rounds_half_up_to_the_cent(dollars: Decimal, cents: int) -> None:
    assert Money.from_decimal(dollars) == Money(cents)


@pytest.mark.parametrize("bad", [D("NaN"), D("sNaN"), D("Infinity"), D("-Infinity")])
def test_from_decimal_rejects_non_finite(bad: Decimal) -> None:
    with pytest.raises(ValueError):
        Money.from_decimal(bad)


def test_from_decimal_ignores_the_callers_decimal_context() -> None:
    with localcontext() as ctx:
        ctx.prec = 3
        assert Money.from_decimal(D("123456.785")) == Money(12_345_679)


def test_from_decimal_matches_reference_on_a_grid() -> None:
    for thousandths in range(-20_000, 20_001, 7):
        dollars = D(thousandths).scaleb(-3)
        assert Money.from_decimal(dollars).cents == _reference_cents(dollars), dollars


# --- to_decimal ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("cents", "text"),
    [
        (0, "0.00"),
        (5, "0.05"),
        (150, "1.50"),
        (-5, "-0.05"),
        (-123_456, "-1234.56"),
        (100_000_000_000_000, "1000000000000.00"),
        (12345678901234567890123456789013, "123456789012345678901234567890.13"),
    ],
)
def test_to_decimal_is_exact_with_two_places(cents: int, text: str) -> None:
    value = Money(cents).to_decimal()
    assert str(value) == text
    assert value.as_tuple().exponent == -2


def test_to_decimal_ignores_the_callers_decimal_context() -> None:
    with localcontext() as ctx:
        ctx.prec = 3
        assert str(Money(123_456_789).to_decimal()) == "1234567.89"


def test_decimal_round_trip() -> None:
    for cents in [*range(-1_000, 1_001), 10**15, -(10**15)]:
        assert Money.from_decimal(Money(cents).to_decimal()) == Money(cents)


# --- add / sub / neg ----------------------------------------------------------------


def test_add_and_sub() -> None:
    assert Money(150) + Money(275) == Money(425)
    assert Money(150) - Money(275) == Money(-125)
    assert Money(-150) + Money(-25) == Money(-175)
    assert Money(-150) - Money(-25) == Money(-125)


def test_zero_is_the_identity() -> None:
    m = Money(-987)
    assert m + ZERO == m
    assert ZERO + m == m
    assert m - ZERO == m
    assert m - m == ZERO


def test_neg() -> None:
    assert -Money(150) == Money(-150)
    assert -Money(-150) == Money(150)
    assert -ZERO == ZERO
    assert ZERO - Money(42) == -Money(42)


def test_arithmetic_returns_new_money_and_leaves_operands_alone() -> None:
    a, b = Money(100), Money(1)
    total = a + b
    assert isinstance(total, Money)
    assert isinstance(a - b, Money)
    assert isinstance(-a, Money)
    assert (a, b) == (Money(100), Money(1))


def test_large_amounts_add_exactly() -> None:
    big = Money(10**20 + 1)
    assert big + big == Money(2 * 10**20 + 2)
    assert big - Money(1) == Money(10**20)


@pytest.mark.parametrize("other", [1, 1.5, D("1.00"), None])
def test_arithmetic_with_non_money_raises_type_error(other: Any) -> None:
    with pytest.raises(TypeError):
        _ = Money(100) + other
    with pytest.raises(TypeError):
        _ = Money(100) - other
    with pytest.raises(TypeError):
        _ = other + Money(100)


# --- scale --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("cents", "rate", "expected"),
    [
        # 401k-style rates (11% and 6%) on a salary
        (7_500_000, D("0.11"), 825_000),
        (5_234_567, D("0.06"), 314_074),  # 314074.02 -> 314074
        (5_234_575, D("0.06"), 314_075),  # 314074.5  -> 314075 (half up)
        # FICA-style rates with more digits
        (10_000_000, D("0.0765"), 765_000),
        (12_345, D("0.062"), 765),  # 765.39 -> 765
        # rounding at half a cent
        (1, D("0.5"), 1),
        (5, D("0.5"), 3),
        (4, D("0.5"), 2),
        (3, D("0.5"), 2),
        (-1, D("0.5"), -1),
        (-5, D("0.5"), -3),
        (1, D("0.49"), 0),
        # zero, identity, above one, negative rate
        (123_456, D("0"), 0),
        (0, D("0.11"), 0),
        (123_456, D("1"), 123_456),
        (100, D("1.5"), 150),
        (100, D("-0.25"), -25),
        (-100, D("-0.25"), 25),
        # very large salary
        (10_000_000_000_00, D("0.062"), 62_000_000_000),
        (10**30 + 1, D("0.5"), 5 * 10**29 + 1),
    ],
)
def test_scale_rounds_half_up_to_the_cent(cents: int, rate: Decimal, expected: int) -> None:
    assert Money(cents).scale(rate) == Money(expected)


def test_scale_matches_reference_on_a_grid() -> None:
    rates = [D("0.11"), D("0.06"), D("0.0145"), D("0.062"), D("0.333"), D("-0.07"), D("2.5")]
    for cents in range(-3_000, 3_001, 13):
        for rate in rates:
            expected = _reference_cents(D(cents) * rate / 100)
            assert Money(cents).scale(rate).cents == expected, (cents, rate)


@pytest.mark.parametrize("bad", [D("NaN"), D("Infinity"), D("-Infinity")])
def test_scale_rejects_non_finite_rates(bad: Decimal) -> None:
    with pytest.raises(ValueError):
        Money(100).scale(bad)


def test_scale_ignores_the_callers_decimal_context() -> None:
    with localcontext() as ctx:
        ctx.prec = 2
        assert Money(123_456_789).scale(D("0.11")) == Money(13_580_247)  # 13580246.79


# --- monthly ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("yearly", "monthly"),
    [
        (12_000_000, 1_000_000),  # $120,000.00 -> $10,000.00
        (10_000, 833),  # $100.00 -> $8.3333 -> $8.33
        (10_004, 834),  # 833.67 -> 834
        (100, 8),  # $1.00 -> 8.33 cents -> 8
        (0, 0),
        (5, 0),  # 0.4166 -> 0
        (6, 1),  # 0.5 exactly -> 1 (half up)
        (18, 2),  # 1.5 -> 2
        (30, 3),  # 2.5 -> 3
        (-6, -1),  # -0.5 -> -1 (half away from zero)
        (-5, 0),
        (-10_000, -833),
        (-10_004, -834),
        (12 * 10**25 + 6, 10**25 + 1),
    ],
)
def test_monthly_divides_by_twelve_half_up(yearly: int, monthly: int) -> None:
    assert Money(yearly).monthly() == Money(monthly)


def test_monthly_matches_reference_on_a_grid() -> None:
    for cents in range(-5_000, 5_001):
        expected = _reference_cents(D(cents) / 12 / 100)
        assert Money(cents).monthly().cents == expected, cents


# --- inputs that are not Decimal, or absurd Decimals (T01 review findings) ------------


@pytest.mark.parametrize("bad", [1.5, 0.11, 1, "1.50", None])
def test_from_decimal_rejects_non_decimal(bad: Any) -> None:
    with pytest.raises(TypeError):
        Money.from_decimal(bad)


@pytest.mark.parametrize("bad", [0.11, 1, "0.11", None])
def test_scale_rejects_non_decimal_rates(bad: Any) -> None:
    with pytest.raises(TypeError):
        Money(100).scale(bad)


@pytest.mark.parametrize("bad", [D("1E-999999999"), D("1E+999999999"), D("5E-101")])
def test_absurd_exponents_are_rejected_not_computed(bad: Decimal) -> None:
    # A typed-in rate like 1E-999999999 would otherwise build a 10**999999999 integer and hang.
    with pytest.raises(ValueError):
        Money.from_decimal(bad)
    with pytest.raises(ValueError):
        Money(100).scale(bad)


def test_exponent_limit_still_allows_realistic_values() -> None:
    assert Money.from_decimal(D("1E-100")) == ZERO
    assert Money(100).scale(D("1E+20")) == Money(100 * 10**20)


# --- properties (Hypothesis) ----------------------------------------------------------

cents_st = st.integers(min_value=-(10**18), max_value=10**18)
money_st = cents_st.map(Money)
dollars_st = st.decimals(
    min_value=-(10**12), max_value=10**12, places=5, allow_nan=False, allow_infinity=False
)
rate_st = st.decimals(min_value=-10, max_value=10, places=6, allow_nan=False, allow_infinity=False)


def _oracle(compute: Any) -> int:
    """Run `compute()` (a Decimal expression in dollars) at high precision, then round to cents."""
    with localcontext() as ctx:
        ctx.prec = 200
        return _reference_cents(compute())


@given(money_st, money_st, money_st)
def test_addition_is_commutative_and_associative(a: Money, b: Money, c: Money) -> None:
    assert a + b == b + a
    assert (a + b) + c == a + (b + c)


@given(money_st, money_st)
def test_sub_is_add_of_neg(a: Money, b: Money) -> None:
    assert a - b == a + (-b)
    assert a - b + b == a
    assert -(a - b) == b - a
    assert -a + a == ZERO


@given(money_st)
def test_to_decimal_round_trips(m: Money) -> None:
    assert Money.from_decimal(m.to_decimal()) == m
    assert m.to_decimal().as_tuple().exponent == -2


@given(dollars_st)
def test_from_decimal_agrees_with_quantize(dollars: Decimal) -> None:
    assert Money.from_decimal(dollars).cents == _oracle(lambda: dollars)


@given(cents_st, rate_st)
def test_scale_agrees_with_quantize(cents: int, rate: Decimal) -> None:
    assert Money(cents).scale(rate).cents == _oracle(lambda: D(cents) * rate / 100)


@given(cents_st)
def test_monthly_agrees_with_quantize(cents: int) -> None:
    assert Money(cents).monthly().cents == _oracle(lambda: D(cents) / 12 / 100)


@given(money_st)
def test_monthly_is_within_half_a_cent_of_a_twelfth(m: Money) -> None:
    assert abs(m.monthly().cents * 12 - m.cents) <= 6


# --- allocate (T03: splitting a joint tax between partners) ---------------------------


def test_allocate_splits_in_proportion_and_sums_exactly() -> None:
    assert Money(1000).allocate([Money(1), Money(1)]) == (Money(500), Money(500))
    # 100 / 3: cumulative rounding gives 33, 67 - 33, 100 - 67
    assert Money(100).allocate([Money(1)] * 3) == (Money(33), Money(34), Money(33))


def test_allocate_the_joint_federal_tax_of_the_stand_in_scenario() -> None:
    # $14,680.00 split $85,000 : $62,000 -> 8,488.4354... and 6,191.5646... (T03)
    parts = Money(1_468_000).allocate([Money(8_500_000), Money(6_200_000)])
    assert parts == (Money(848_844), Money(619_156))


def test_allocate_rounds_half_up_and_keeps_the_total() -> None:
    assert Money(1).allocate([Money(1), Money(1)]) == (Money(1), ZERO)
    assert Money(-1).allocate([Money(1), Money(1)]) == (Money(-1), ZERO)
    assert Money(3).allocate([Money(1), Money(1)]) == (Money(2), Money(1))


def test_allocate_gives_nothing_to_a_zero_weight() -> None:
    assert Money(100).allocate([ZERO, Money(5), ZERO]) == (ZERO, Money(100), ZERO)


def test_allocate_zero_over_zero_weights_is_zero() -> None:
    assert ZERO.allocate([ZERO, ZERO]) == (ZERO, ZERO)


def test_allocate_rejects_bad_weights() -> None:
    with pytest.raises(ValueError, match="weight"):
        Money(100).allocate([ZERO, ZERO])  # nothing to split by
    with pytest.raises(ValueError, match="weight"):
        Money(100).allocate([Money(-1), Money(2)])
    with pytest.raises(ValueError, match="weight"):
        Money(100).allocate([])
    with pytest.raises(TypeError):
        Money(100).allocate([1, 2])  # pyright: ignore[reportArgumentType]


weights_st = st.lists(st.integers(min_value=0, max_value=10**12), min_size=1, max_size=5).filter(
    lambda ws: sum(ws) > 0
)


@given(cents_st, weights_st)
def test_allocate_sums_exactly_and_each_part_is_within_a_cent_of_its_share(
    cents: int, weights: list[int]
) -> None:
    parts = Money(cents).allocate([Money(w) for w in weights])
    total = sum(weights)
    assert len(parts) == len(weights)
    assert sum(p.cents for p in parts) == cents
    for part, weight in zip(parts, weights, strict=True):
        # |part - cents * weight / total| < 1 cent, in integers
        assert abs(part.cents * total - cents * weight) < total
