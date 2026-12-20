"""T03: the tax engine against a small made-up table whose numbers are easy to check by hand.

The real 2026 table and the hand-worked household scenario are in
tests/integration/test_take_home_2026.py.
"""

import ast
import dataclasses
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, localcontext
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from finance_app.domain.models import FilingStatus, RetirementType, UserId
from finance_app.domain.money import ZERO, Money
from finance_app.domain.tax import engine
from finance_app.domain.tax.engine import (
    PersonTaxInput,
    TaxBreakdown,
    compute_household_tax,
    fica,
    progressive_tax,
    retirement_contribution,
)
from finance_app.domain.tax.tables import (
    Bracket,
    FederalRules,
    FicaRules,
    StateRules,
    TaxYearTable,
)

D = Decimal
S, J = FilingStatus.SINGLE, FilingStatus.MARRIED_JOINT
ROTH, TRAD = RetirementType.ROTH, RetirementType.TRADITIONAL
A, B, C = UserId(1), UserId(2), UserId(3)


def usd(dollars: int | str) -> Money:
    return Money.from_decimal(D(dollars))


def brackets(*rows: tuple[int, str]) -> tuple[Bracket, ...]:
    return tuple(Bracket(usd(floor), D(rate)) for floor, rate in rows)


# Made-up rules: federal 10% then 20%; FICA 6% to $100k + 1% + 1% over the threshold;
# "OK" a flat 5% after deduction and $1,000 per person; "TX" no income tax.
FICA = FicaRules(
    ss_rate=D("0.06"),
    ss_wage_base=usd(100_000),
    medicare_rate=D("0.01"),
    additional_medicare_rate=D("0.01"),
    additional_medicare_threshold={S: usd(150_000), J: usd(200_000)},
)
TABLE = TaxYearTable(
    year=2099,
    federal=FederalRules(
        standard_deduction={S: usd(10_000), J: usd(20_000)},
        brackets={
            S: brackets((0, "0.10"), (10_000, "0.20")),
            J: brackets((0, "0.10"), (20_000, "0.20")),
        },
    ),
    fica=FICA,
    retirement_deferral_limit=usd(20_000),
    states={
        "OK": StateRules(
            "OK",
            {S: usd(5_000), J: usd(10_000)},
            usd(1_000),
            {S: brackets((0, "0.05")), J: brackets((0, "0.05"))},
        ),
        "TX": StateRules("TX", {S: ZERO, J: ZERO}, ZERO, {S: (), J: ()}),
    },
    sources={"test": "https://www.irs.gov/test"},
)


def person(
    uid: UserId = A,
    gross: int | str = 50_000,
    pct: str = "0",
    kind: RetirementType = ROTH,
    state: str = "OK",
) -> PersonTaxInput:
    return PersonTaxInput(uid, usd(gross), state, D(pct), kind)


def breakdown(*dollars: int | str) -> TaxBreakdown:
    """gross, retirement, federal, state, social_security, medicare, additional_medicare, net."""
    return TaxBreakdown(*(usd(d) for d in dollars))


# --- progressive_tax ---------------------------------------------------------------------


def test_progressive_tax_by_hand() -> None:
    single = TABLE.federal.brackets[S]
    assert progressive_tax(usd(10_000), single) == usd(1_000)  # 10,000 x 10%
    assert progressive_tax(usd(15_000), single) == usd(2_000)  # 1,000 + 5,000 x 20%
    assert progressive_tax(usd("10000.01"), single) == usd("1000.00")  # 1,000 + 0.002
    assert progressive_tax(usd("10000.03"), single) == usd("1000.01")  # 1,000 + 0.006


@pytest.mark.parametrize("taxable", [ZERO, Money(-1), usd(-50_000)])
def test_no_tax_on_zero_or_negative_taxable_income(taxable: Money) -> None:
    assert progressive_tax(taxable, TABLE.federal.brackets[S]) == ZERO


def test_no_brackets_means_no_tax() -> None:
    assert progressive_tax(usd(1_000_000), ()) == ZERO


def test_progressive_tax_rounds_once_not_per_bracket() -> None:
    # Two one-cent slices at 40% are 0.4 + 0.4 = 0.8 cent -> 1 cent. Rounding each slice would
    # give 0 + 0.
    rows = (Bracket(ZERO, D("0.4")), Bracket(Money(1), D("0.4")))
    assert progressive_tax(Money(2), rows) == Money(1)


def test_progressive_tax_rounds_half_up() -> None:
    rows = (Bracket(ZERO, D("0.5")),)
    assert progressive_tax(Money(1), rows) == Money(1)  # 0.5 cent -> 1
    assert progressive_tax(Money(3), rows) == Money(2)  # 1.5 cents -> 2


def test_progressive_tax_does_not_depend_on_the_callers_decimal_context() -> None:
    rows = TABLE.federal.brackets[S]
    expected = progressive_tax(usd("123456.78"), rows)
    with localcontext() as ctx:
        ctx.prec = 2
        ctx.rounding = ROUND_DOWN
        assert progressive_tax(usd("123456.78"), rows) == expected


@pytest.mark.parametrize(
    "rows",
    [
        (Bracket(ZERO, D("0.1")), Bracket(ZERO, D("0.2"))),
        (Bracket(usd(10), D("0.1")), Bracket(usd(5), D("0.2"))),
    ],
)
def test_progressive_tax_rejects_floors_that_do_not_climb(rows: tuple[Bracket, ...]) -> None:
    with pytest.raises(ValueError, match="floor"):
        progressive_tax(usd(100), rows)


def test_progressive_tax_rejects_non_money() -> None:
    with pytest.raises(TypeError):
        progressive_tax(100, TABLE.federal.brackets[S])  # pyright: ignore[reportArgumentType]


def _oracle_tax(taxable_cents: int, rows: list[tuple[int, Decimal]]) -> int:
    """Independent oracle: exact Fractions, then ROUND_HALF_UP via Decimal.quantize."""
    total = Fraction(0)
    for i, (floor, rate) in enumerate(rows):
        top = rows[i + 1][0] if i + 1 < len(rows) else None
        high = taxable_cents if top is None else min(taxable_cents, top)
        if high > floor:
            total += (high - floor) * Fraction(rate)
    with localcontext() as ctx:
        ctx.prec = 200
        exact = D(total.numerator) / D(total.denominator)
        return int(exact.quantize(D(1), rounding=ROUND_HALF_UP))


bracket_rows_st = st.lists(
    st.tuples(
        st.integers(min_value=1, max_value=10**10),
        st.decimals(min_value=0, max_value=D("0.999"), places=4),
    ),
    max_size=7,
).map(
    lambda gaps: [
        (sum(g for g, _ in gaps[:i]), rate) for i, rate in enumerate(sorted(r for _, r in gaps))
    ]
)


@given(st.integers(min_value=-(10**6), max_value=10**12), bracket_rows_st)
def test_progressive_tax_matches_an_exact_oracle(
    taxable: int, rows: list[tuple[int, Decimal]]
) -> None:
    table_rows = tuple(Bracket(Money(f), r) for f, r in rows)
    expected = _oracle_tax(taxable, rows) if taxable > 0 else 0
    assert progressive_tax(Money(taxable), table_rows) == Money(expected)


@given(st.integers(min_value=0, max_value=10**11), st.integers(min_value=0, max_value=10**9))
def test_more_income_never_means_less_tax(taxable: int, more: int) -> None:
    rows = TABLE.federal.brackets[J]
    assert progressive_tax(Money(taxable + more), rows).cents >= (
        progressive_tax(Money(taxable), rows).cents
    )


# --- retirement_contribution ---------------------------------------------------------------


def test_retirement_is_a_percent_of_gross() -> None:
    assert retirement_contribution(usd(85_000), D("0.11"), usd(24_500)) == usd(9_350)
    assert retirement_contribution(usd(62_000), D("0.06"), usd(24_500)) == usd(3_720)


def test_retirement_is_capped_at_the_limit() -> None:
    assert retirement_contribution(usd(250_000), D("0.11"), usd(24_500)) == usd(24_500)
    assert retirement_contribution(usd(250_000), D("0.098"), usd(24_500)) == usd(24_500)  # at it
    assert retirement_contribution(usd(250_000), D("0.0979"), usd(24_500)) == usd(24_475)


def test_retirement_zero_and_full_percent() -> None:
    assert retirement_contribution(usd(85_000), D(0), usd(24_500)) == ZERO
    assert retirement_contribution(usd(10_000), D(1), usd(24_500)) == usd(10_000)
    assert retirement_contribution(ZERO, D("0.11"), usd(24_500)) == ZERO


def test_retirement_rounds_half_up() -> None:
    assert retirement_contribution(Money(5), D("0.1"), usd(1)) == Money(1)  # 0.5 cent -> 1


@pytest.mark.parametrize("pct", [D("-0.01"), D("1.01"), D("NaN"), D("Infinity"), D("-0")])
def test_retirement_percent_must_be_between_0_and_1(pct: Decimal) -> None:
    with pytest.raises(ValueError, match="retirement"):
        retirement_contribution(usd(85_000), pct, usd(24_500))


def test_retirement_rejects_float_and_negative_amounts() -> None:
    with pytest.raises(TypeError):
        retirement_contribution(usd(85_000), 0.11, usd(24_500))  # pyright: ignore[reportArgumentType]
    with pytest.raises(ValueError, match="gross"):
        retirement_contribution(usd(-1), D("0.11"), usd(24_500))
    with pytest.raises(ValueError, match="limit"):
        retirement_contribution(usd(1), D("0.11"), usd(-1))


# --- fica ----------------------------------------------------------------------------------


def test_fica_below_the_wage_base() -> None:
    assert fica(usd(50_000), FICA, S) == (usd(3_000), usd(500), ZERO)


def test_social_security_stops_at_the_wage_base_and_medicare_does_not() -> None:
    assert fica(usd(100_000), FICA, S) == (usd(6_000), usd(1_000), ZERO)
    assert fica(usd(120_000), FICA, S) == (usd(6_000), usd(1_200), ZERO)


def test_additional_medicare_above_the_threshold_for_the_filing_status() -> None:
    assert fica(usd(150_000), FICA, S)[2] == ZERO  # at the threshold
    assert fica(usd(180_000), FICA, S)[2] == usd(300)  # 30,000 x 1%
    assert fica(usd(180_000), FICA, J)[2] == ZERO  # joint threshold is 200,000
    assert fica(usd(250_000), FICA, J)[2] == usd(500)


def test_fica_on_zero_and_rejects_negative() -> None:
    assert fica(ZERO, FICA, S) == (ZERO, ZERO, ZERO)
    with pytest.raises(ValueError, match="gross"):
        fica(usd(-1), FICA, S)


# --- PersonTaxInput and TaxBreakdown ----------------------------------------------------------


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"gross_annual": 50_000}, TypeError),
        ({"gross_annual": usd(-1)}, ValueError),
        ({"retirement_pct": 0.11}, TypeError),
        ({"retirement_pct": D("1.5")}, ValueError),
        ({"retirement_pct": D("NaN")}, ValueError),
        ({"retirement_type": "roth"}, TypeError),
        ({"state": 40}, TypeError),
    ],
)
def test_person_input_is_checked(change: dict[str, Any], error: type[Exception]) -> None:
    with pytest.raises(error):
        dataclasses.replace(person(), **change)


def test_breakdown_net_must_be_gross_minus_retirement_and_taxes() -> None:
    breakdown(50_000, 5_000, 7_000, 2_200, 3_000, 500, 0, 32_300)  # adds up
    with pytest.raises(ValueError, match="net"):
        breakdown(50_000, 5_000, 7_000, 2_200, 3_000, 500, 0, 32_301)


def test_breakdown_amounts_must_not_be_negative_except_net() -> None:
    with pytest.raises(ValueError, match="federal"):
        breakdown(1_000, 0, -10, 0, 0, 0, 0, 1_010)
    breakdown(1_000, 1_000, 100, 0, 62, 15, 0, -177)  # 100% to the 401k: net below zero


def test_monthly_divides_each_line_and_net_still_adds_up() -> None:
    yearly = breakdown(50_000, 5_000, 7_000, 2_200, 3_000, 500, 0, 32_300)
    assert yearly.monthly() == breakdown(
        "4166.67", "416.67", "583.33", "183.33", 250, "41.67", 0, "2691.67"
    )


money_st = st.integers(min_value=0, max_value=10**12).map(Money)


@given(st.lists(money_st, min_size=7, max_size=7))
def test_monthly_net_adds_up_and_is_within_cents_of_a_twelfth(lines: list[Money]) -> None:
    gross, retirement, federal, state, ss, medicare, additional = lines
    net = gross - retirement - federal - state - ss - medicare - additional
    yearly = TaxBreakdown(gross, retirement, federal, state, ss, medicare, additional, net)
    month = yearly.monthly()  # its own __post_init__ checks that net adds up
    assert abs(month.net.cents * 12 - net.cents) <= 7 * 6  # 7 lines, each within half a cent


# --- compute_household_tax: single ----------------------------------------------------------


def test_single_roth_by_hand() -> None:
    # retirement 10% = 5,000 (after tax). federal: 50,000 - 10,000 = 40,000 -> 1,000 + 6,000.
    # state: 50,000 - 5,000 - 1,000 = 44,000 x 5% = 2,200. FICA 3,000 + 500.
    result = compute_household_tax([person(gross=50_000, pct="0.10")], S, TABLE)
    expected = breakdown(50_000, 5_000, 7_000, 2_200, 3_000, 500, 0, 32_300)
    assert result.filing_status is S
    assert dict(result.per_person) == {A: expected}
    assert result.combined == expected


def test_single_traditional_lowers_income_tax_but_not_fica() -> None:
    # wages 45,000. federal: 35,000 -> 1,000 + 5,000. state: 39,000 x 5% = 1,950.
    result = compute_household_tax([person(gross=50_000, pct="0.10", kind=TRAD)], S, TABLE)
    assert result.per_person[A] == breakdown(50_000, 5_000, 6_000, 1_950, 3_000, 500, 0, 33_550)


def test_roth_changes_only_the_retirement_line_and_net() -> None:
    none = compute_household_tax([person(pct="0")], S, TABLE).per_person[A]
    roth = compute_household_tax([person(pct="0.10")], S, TABLE).per_person[A]
    assert dataclasses.replace(roth, retirement=ZERO, net=none.net) == none
    assert roth.net == none.net - usd(5_000)


def test_income_below_the_standard_deduction_owes_no_income_tax() -> None:
    result = compute_household_tax([person(gross=5_000)], S, TABLE).per_person[A]
    assert (result.federal, result.state) == (ZERO, ZERO)
    assert (result.social_security, result.medicare) == (usd(300), usd(50))


def test_single_taxes_each_person_separately() -> None:
    result = compute_household_tax(
        [person(A, 50_000, "0.10"), person(B, 180_000, state="TX")], S, TABLE
    )
    assert result.per_person[A] == breakdown(50_000, 5_000, 7_000, 2_200, 3_000, 500, 0, 32_300)
    # federal: 170,000 -> 1,000 + 32,000. no state tax. SS capped; additional 30,000 x 1%.
    assert result.per_person[B] == breakdown(180_000, 0, 33_000, 0, 6_000, 1_800, 300, 138_900)
    assert result.combined == breakdown(230_000, 5_000, 40_000, 2_200, 9_000, 2_300, 300, 171_200)


def test_retirement_is_capped_inside_the_household_calculation() -> None:
    result = compute_household_tax([person(gross=300_000, pct="0.5")], S, TABLE)
    assert result.per_person[A].retirement == usd(20_000)


# --- compute_household_tax: married filing jointly --------------------------------------------


def test_joint_by_hand_split_by_share_of_taxable_income() -> None:
    # joint wages 80,000. federal: 80,000 - 20,000 = 60,000 -> 2,000 + 8,000 = 10,000.
    # state: 80,000 - 10,000 - 2 x 1,000 = 68,000 x 5% = 3,400. split 50 : 30.
    result = compute_household_tax([person(A, 50_000), person(B, 30_000)], J, TABLE)
    assert result.per_person[A] == breakdown(50_000, 0, 6_250, 2_125, 3_000, 500, 0, 38_125)
    assert result.per_person[B] == breakdown(30_000, 0, 3_750, 1_275, 1_800, 300, 0, 22_875)
    assert result.combined == breakdown(80_000, 0, 10_000, 3_400, 4_800, 800, 0, 61_000)


def test_joint_split_uses_wages_after_traditional_401k() -> None:
    # A: 50,000 - 10,000 traditional = 40,000 wages; B 40,000. joint 80,000 as above, split 1:1.
    result = compute_household_tax([person(A, 50_000, "0.20", TRAD), person(B, 40_000)], J, TABLE)
    assert result.per_person[A].federal == result.per_person[B].federal == usd(5_000)
    # T03 review: the Oklahoma share is split by taxable wages too (state 3,400 -> 1,700 each)
    assert result.per_person[A].state == result.per_person[B].state == usd(1_700)


def test_joint_additional_medicare_uses_combined_wages() -> None:
    # each 150,000: single threshold 150,000 -> none; joint 300,000 - 200,000 = 100,000 x 1%.
    pair = [person(A, 150_000), person(B, 150_000)]
    single = compute_household_tax(pair, S, TABLE)
    joint = compute_household_tax(pair, J, TABLE)
    assert [p.additional_medicare for p in single.per_person.values()] == [ZERO, ZERO]
    assert [p.additional_medicare for p in joint.per_person.values()] == [usd(500), usd(500)]


def test_joint_additional_medicare_is_split_by_wages() -> None:
    joint = compute_household_tax([person(A, 300_000), person(B, 0)], J, TABLE)
    assert joint.per_person[A].additional_medicare == usd(1_000)
    assert joint.per_person[B].additional_medicare == ZERO


def test_joint_additional_medicare_ignores_a_traditional_401k() -> None:
    # T03 review: A 300,000 with 50% traditional (capped 20,000), B 0. Medicare wages are still
    # 300,000 -> (300,000 - 200,000) x 1% = 1,000, all A's (split by gross, not taxable wages).
    joint = compute_household_tax([person(A, 300_000, "0.5", TRAD), person(B, 0)], J, TABLE)
    assert joint.per_person[A].additional_medicare == usd(1_000)
    assert joint.per_person[B].additional_medicare == ZERO


def test_joint_with_no_income_owes_nothing() -> None:
    result = compute_household_tax([person(A, 0), person(B, 0)], J, TABLE)
    assert result.combined == breakdown(0, 0, 0, 0, 0, 0, 0, 0)


def test_joint_in_a_state_without_income_tax() -> None:
    result = compute_household_tax(
        [person(A, 50_000, state="TX"), person(B, 30_000, state="TX")], J, TABLE
    )
    assert result.combined.state == ZERO
    assert result.combined.federal == usd(10_000)


# --- compute_household_tax: errors ----------------------------------------------------------


def test_joint_needs_one_state() -> None:
    with pytest.raises(ValueError, match="state"):
        compute_household_tax([person(A, state="OK"), person(B, state="TX")], J, TABLE)


@pytest.mark.parametrize(
    ("status", "states"),
    [(S, ["KS", "KS"]), (J, ["KS", "KS"]), (S, ["OK", "KS"])],  # T03 review: not just the first
)
def test_a_state_missing_from_the_table_is_an_error(
    status: FilingStatus, states: list[str]
) -> None:
    people = [person(A, state=states[0]), person(B, state=states[1])]
    with pytest.raises(ValueError, match="KS"):
        compute_household_tax(people, status, TABLE)


@pytest.mark.parametrize("count", [1, 3])
def test_joint_needs_exactly_two_people(count: int) -> None:
    people = [person(UserId(i)) for i in range(1, count + 1)]
    with pytest.raises(ValueError, match="two"):
        compute_household_tax(people, J, TABLE)


def test_household_needs_people_with_distinct_ids() -> None:
    with pytest.raises(ValueError, match="no people"):
        compute_household_tax([], S, TABLE)
    with pytest.raises(ValueError, match="user_id"):
        compute_household_tax([person(A), person(A)], S, TABLE)


def test_filing_status_must_be_a_filing_status() -> None:
    with pytest.raises(TypeError):
        compute_household_tax([person()], "single", TABLE)  # pyright: ignore[reportArgumentType]


def test_result_is_read_only() -> None:
    result = compute_household_tax([person()], S, TABLE)
    with pytest.raises(TypeError):
        result.per_person[B] = result.combined  # pyright: ignore[reportIndexIssue]
    with pytest.raises(TypeError):  # T03 review round 2: the monthly result too
        result.monthly().per_person[B] = result.combined  # pyright: ignore[reportIndexIssue]


def test_people_must_be_person_tax_input() -> None:
    # T03 review round 2: a bad element is a TypeError naming the type, not an AttributeError
    with pytest.raises(TypeError, match="PersonTaxInput"):
        compute_household_tax([person(A), "x"], S, TABLE)  # pyright: ignore[reportArgumentType]


def test_a_one_shot_iterator_of_people_is_taxed_not_silently_dropped() -> None:
    # T03 review round 2: checking the people used up a generator, so it came back as zero tax
    listed = compute_household_tax([person(A), person(B)], S, TABLE)
    once = compute_household_tax(iter([person(A), person(B)]), S, TABLE)  # pyright: ignore[reportArgumentType]
    assert once == listed


# --- properties --------------------------------------------------------------------------------

pct_st = st.decimals(min_value=0, max_value=1, places=2)
person_st = st.tuples(
    st.integers(min_value=0, max_value=10**8),  # up to $1,000,000.00
    pct_st,
    st.sampled_from(list(RetirementType)),
)


def _people(raw: list[tuple[int, Decimal, RetirementType]]) -> list[PersonTaxInput]:
    return [
        PersonTaxInput(UserId(i), Money(g), "OK", pct, kind)
        for i, (g, pct, kind) in enumerate(raw, start=1)
    ]


def _sum(items: list[Money]) -> Money:
    return sum(items, ZERO)


@given(st.lists(person_st, min_size=2, max_size=2), st.sampled_from(list(FilingStatus)))
def test_combined_is_the_sum_of_the_people(
    raw: list[tuple[int, Decimal, RetirementType]], status: FilingStatus
) -> None:
    result = compute_household_tax(_people(raw), status, TABLE)
    people = list(result.per_person.values())
    for field in dataclasses.fields(TaxBreakdown):
        assert getattr(result.combined, field.name) == _sum(
            [getattr(p, field.name) for p in people]
        )


@given(st.lists(person_st, min_size=2, max_size=2))
def test_joint_income_tax_is_the_tax_on_combined_income_split_exactly(
    raw: list[tuple[int, Decimal, RetirementType]],
) -> None:
    people = _people(raw)
    result = compute_household_tax(people, J, TABLE)
    wages = _sum(
        [
            p.gross_annual - (b.retirement if p.retirement_type is TRAD else ZERO)
            for p, b in zip(people, result.per_person.values(), strict=True)
        ]
    )
    assert result.combined.federal == progressive_tax(
        wages - TABLE.federal.standard_deduction[J], TABLE.federal.brackets[J]
    )
    ok = TABLE.states["OK"]
    assert result.combined.state == progressive_tax(
        wages - ok.standard_deduction[J] - ok.personal_exemption - ok.personal_exemption,
        ok.brackets[J],
    )


@given(person_st, person_st, st.sampled_from(list(FilingStatus)))
def test_traditional_never_owes_more_income_tax_than_roth_and_fica_is_the_same(
    raw: tuple[int, Decimal, RetirementType],
    other: tuple[int, Decimal, RetirementType],
    status: FilingStatus,
) -> None:
    # T03 review: also for married filing jointly, where additional Medicare is joint
    gross, pct, _ = raw
    roth = compute_household_tax(_people([(gross, pct, ROTH), other]), status, TABLE).combined
    trad = compute_household_tax(_people([(gross, pct, TRAD), other]), status, TABLE).combined
    assert trad.federal.cents <= roth.federal.cents
    assert trad.state.cents <= roth.state.cents
    assert trad.retirement == roth.retirement
    fica_lines = ("social_security", "medicare", "additional_medicare")
    assert [getattr(trad, f) for f in fica_lines] == [getattr(roth, f) for f in fica_lines]


@given(st.lists(person_st, min_size=2, max_size=2), st.sampled_from(list(FilingStatus)))
def test_the_order_of_people_does_not_change_anyones_tax(
    raw: list[tuple[int, Decimal, RetirementType]], status: FilingStatus
) -> None:
    # T03 review: a half-cent tie in the joint split must not go to whoever is listed first
    people = _people(raw)
    forward = compute_household_tax(people, status, TABLE)
    backward = compute_household_tax(people[::-1], status, TABLE)
    assert dict(forward.per_person) == dict(backward.per_person)
    assert forward.combined == backward.combined


def test_a_half_cent_tie_goes_to_the_lower_user_id_whatever_the_order() -> None:
    # 2 x 50,000.03 joint: wages 100,000.06 - 20,000 = 80,000.06 -> 2,000 + 60,000.06 x 20%
    # = 14,000.012 -> 14,000.01, so 7,000.005 each: the tie's cent goes to the lower id.
    for order in ([A, B], [B, A]):
        people = [person(uid, "50000.03") for uid in order]
        federal = compute_household_tax(people, J, TABLE).per_person
        assert (federal[A].federal, federal[B].federal) == (usd("7000.01"), usd(7_000))


@given(st.lists(person_st, min_size=1, max_size=2), st.sampled_from(list(FilingStatus)))
def test_household_monthly_is_the_sum_of_each_persons_monthly(
    raw: list[tuple[int, Decimal, RetirementType]], status: FilingStatus
) -> None:
    # T03 review: the household column must add up to the per-person columns on screen
    if status is J and len(raw) != 2:
        return
    result = compute_household_tax(_people(raw), status, TABLE)
    month = result.monthly()
    assert month.filing_status is status
    assert dict(month.per_person) == {u: b.monthly() for u, b in result.per_person.items()}
    for field in dataclasses.fields(TaxBreakdown):
        assert getattr(month.combined, field.name) == _sum(
            [getattr(b, field.name) for b in month.per_person.values()]
        )


def test_household_monthly_by_hand() -> None:
    # T03 review example: 85,000.06 + 62,000.06 single on the 2026 table gave a household
    # monthly net 1 cent below the two people's. Here: two people at 50,000.06 and 30,000.06.
    result = compute_household_tax([person(A, "50000.06"), person(B, "30000.06")], S, TABLE)
    month = result.monthly()
    assert month.combined.net == month.per_person[A].net + month.per_person[B].net


@given(person_st)
def test_single_federal_tax_matches_the_exact_oracle(
    raw: tuple[int, Decimal, RetirementType],
) -> None:
    gross, _, kind = raw
    result = compute_household_tax(_people([raw]), S, TABLE).combined
    wages = gross - (result.retirement.cents if kind is TRAD else 0)
    taxable = wages - TABLE.federal.standard_deduction[S].cents
    rows = [(b.floor.cents, b.rate) for b in TABLE.federal.brackets[S]]
    assert result.federal.cents == (_oracle_tax(taxable, rows) if taxable > 0 else 0)


# --- ADR-0004: the engine holds no tax numbers ---------------------------------------------


# Integers the engine may spell out: they are structure, not tax rules.
STRUCTURAL_NUMBERS = {0, 1, 2}  # 2: a joint return has exactly two people


def _numbers_in(path: Path) -> list[str]:
    """Numeric literals not in STRUCTURAL_NUMBERS, and string arguments to Decimal(...)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: list[str] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, int | float)
            and not isinstance(node.value, bool)
            and node.value not in STRUCTURAL_NUMBERS
        ):
            found.append(f"line {node.lineno}: {node.value!r}")
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "Decimal"
            and any(isinstance(a, ast.Constant) and isinstance(a.value, str) for a in node.args)
        ):
            found.append(f"line {node.lineno}: Decimal(...)")
    return found


def test_engine_has_no_tax_numbers() -> None:
    # Rates, brackets and limits come only from tax_tables/<year>.toml (ADR-0004).
    assert engine.__file__ is not None
    assert _numbers_in(Path(engine.__file__)) == []


def test_the_number_finder_finds_numbers(tmp_path: Path) -> None:
    bad = tmp_path / "bad.py"
    bad.write_text("RATE = Decimal('0.062')\nBASE = 184500\nok = 1\nrate = 0.5\n", encoding="utf-8")
    assert _numbers_in(bad) == ["line 1: Decimal(...)", "line 2: 184500", "line 4: 0.5"]
