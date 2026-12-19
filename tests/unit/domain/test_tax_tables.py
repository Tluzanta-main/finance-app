"""T02: tax-table types reject impossible data, so every TaxYearTable the engine sees is sane.

These invariants live in the domain types (ADR-0007: make the right thing the only thing), so a
table built by hand in a T03 test is held to the same rules as one loaded from TOML.
"""

from decimal import Decimal
from typing import Any

import pytest

from finance_app.domain.models import FilingStatus
from finance_app.domain.money import Money
from finance_app.domain.tax.tables import (
    Bracket,
    FederalRules,
    FicaRules,
    StateRules,
    TaxYearTable,
)

D = Decimal
S, J = FilingStatus.SINGLE, FilingStatus.MARRIED_JOINT


def usd(dollars: int) -> Money:
    return Money(dollars * 100)


def brackets(*rows: tuple[int, str]) -> tuple[Bracket, ...]:
    return tuple(Bracket(usd(floor), D(rate)) for floor, rate in rows)


PROGRESSIVE = brackets((0, "0.10"), (10_000, "0.20"))


def federal(
    standard_deduction: Any = None,
    by_status: Any = None,
) -> FederalRules:
    return FederalRules(
        standard_deduction=(
            standard_deduction
            if standard_deduction is not None
            else {S: usd(10_000), J: usd(20_000)}
        ),
        brackets=by_status if by_status is not None else {S: PROGRESSIVE, J: PROGRESSIVE},
    )


def fica(
    ss_rate: Any = None,
    ss_wage_base: Any = None,
    threshold: Any = None,
) -> FicaRules:
    return FicaRules(
        ss_rate=ss_rate if ss_rate is not None else D("0.062"),
        ss_wage_base=ss_wage_base if ss_wage_base is not None else usd(100_000),
        medicare_rate=D("0.0145"),
        additional_medicare_rate=D("0.009"),
        additional_medicare_threshold=(
            threshold if threshold is not None else {S: usd(200_000), J: usd(250_000)}
        ),
    )


def state(code: str = "OK", by_status: Any = None, exemption: Any = None) -> StateRules:
    return StateRules(
        code=code,
        standard_deduction={S: usd(5_000), J: usd(10_000)},
        personal_exemption=exemption if exemption is not None else usd(1_000),
        brackets=by_status if by_status is not None else {S: PROGRESSIVE, J: PROGRESSIVE},
    )


def table(
    states: Any = None,
    sources: Any = None,
    year: Any = 2030,
    limit: Any = None,
) -> TaxYearTable:
    return TaxYearTable(
        year=year,
        federal=federal(),
        fica=fica(),
        retirement_deferral_limit=limit if limit is not None else usd(20_000),
        states=states if states is not None else {"OK": state()},
        sources=sources if sources is not None else {"federal": "https://www.irs.gov/x"},
    )


# --- happy path ----------------------------------------------------------------------


def test_a_valid_table_builds() -> None:
    built = table()
    assert built.federal.brackets[S] == PROGRESSIVE
    assert built.states["OK"].personal_exemption == usd(1_000)


def test_a_state_without_income_tax_has_no_brackets() -> None:
    no_tax = state(code="TX", by_status={S: (), J: ()})
    assert no_tax.brackets[S] == ()


def test_brackets_given_as_a_list_are_stored_as_a_tuple() -> None:
    rules = federal(by_status={S: list(PROGRESSIVE), J: list(PROGRESSIVE)})
    assert rules.brackets[S] == PROGRESSIVE
    assert isinstance(rules.brackets[S], tuple)


# --- Bracket ------------------------------------------------------------------------


@pytest.mark.parametrize("bad", [0.1, 1, "0.1", None])
def test_bracket_rate_must_be_a_decimal(bad: Any) -> None:
    with pytest.raises(TypeError):
        Bracket(usd(0), bad)


@pytest.mark.parametrize(
    "bad",
    [D("-0.01"), D("1"), D("1.5"), D("NaN"), D("Infinity"), D("-0")],  # -0: T02 review
)
def test_bracket_rate_must_be_a_finite_fraction(bad: Decimal) -> None:
    with pytest.raises(ValueError):
        Bracket(usd(0), bad)


def test_bracket_floor_must_be_money_and_not_negative() -> None:
    with pytest.raises(TypeError):
        Bracket(0, D("0.1"))  # pyright: ignore[reportArgumentType]
    with pytest.raises(ValueError):
        Bracket(usd(-1), D("0.1"))


# --- bracket sequences ----------------------------------------------------------------


@pytest.mark.parametrize(
    "rows",
    [
        brackets((100, "0.10"), (10_000, "0.20")),  # does not start at 0
        brackets((0, "0.10"), (10_000, "0.20"), (10_000, "0.30")),  # repeated floor
        brackets((0, "0.10"), (20_000, "0.20"), (10_000, "0.30")),  # floors out of order
        brackets((0, "0.20"), (10_000, "0.10")),  # rate goes down (swapped rows)
    ],
)
def test_bracket_sequences_must_start_at_zero_and_climb(rows: tuple[Bracket, ...]) -> None:
    with pytest.raises(ValueError):
        federal(by_status={S: rows, J: PROGRESSIVE})
    with pytest.raises(ValueError):
        state(by_status={S: PROGRESSIVE, J: rows})


def test_a_state_has_income_tax_for_both_statuses_or_neither() -> None:
    # T02 review: empty brackets mean "no income tax" only when every status is empty.
    with pytest.raises(ValueError):
        state(by_status={S: PROGRESSIVE, J: ()})
    with pytest.raises(ValueError):
        state(by_status={S: (), J: PROGRESSIVE})


def test_federal_brackets_must_not_be_empty() -> None:
    with pytest.raises(ValueError):
        federal(by_status={S: (), J: PROGRESSIVE})


def test_brackets_must_hold_bracket_objects() -> None:
    with pytest.raises(TypeError):
        federal(by_status={S: ((0, D("0.1")),), J: PROGRESSIVE})


# --- one entry per filing status --------------------------------------------------------


@pytest.mark.parametrize(
    "mapping",
    [
        {S: usd(1)},  # married filing jointly missing
        {S: usd(1), J: usd(2), "head_of_household": usd(3)},  # status the app doesn't model
        {},
    ],
)
def test_every_per_status_mapping_has_exactly_the_filing_statuses(mapping: Any) -> None:
    with pytest.raises(ValueError):
        federal(standard_deduction=mapping)
    with pytest.raises(ValueError):
        fica(threshold=mapping)


# --- amounts are Money and never negative ---------------------------------------------


def test_amounts_must_not_be_negative() -> None:
    with pytest.raises(ValueError):
        federal(standard_deduction={S: usd(-1), J: usd(1)})
    with pytest.raises(ValueError):
        fica(ss_wage_base=usd(-1))
    with pytest.raises(ValueError):
        fica(threshold={S: usd(1), J: usd(-1)})
    with pytest.raises(ValueError):
        state(exemption=usd(-1))
    with pytest.raises(ValueError):
        table(limit=usd(-1))


def test_amounts_must_be_money() -> None:
    with pytest.raises(TypeError):
        federal(standard_deduction={S: 16_100, J: usd(1)})
    with pytest.raises(TypeError):
        fica(ss_wage_base=184_500)


@pytest.mark.parametrize("bad", [D("-0.062"), D("1"), D("NaN")])
def test_fica_rates_are_fractions(bad: Decimal) -> None:
    with pytest.raises(ValueError):
        fica(ss_rate=bad)


def test_fica_rates_must_be_decimal() -> None:
    with pytest.raises(TypeError):
        fica(ss_rate=0.062)


# --- states and the table -------------------------------------------------------------


@pytest.mark.parametrize("code", ["ok", "OKL", "O", "", "0K"])
def test_state_code_is_a_two_letter_postal_code(code: str) -> None:
    with pytest.raises(ValueError):
        state(code=code)


def test_states_are_keyed_by_their_own_code() -> None:
    with pytest.raises(ValueError):
        table(states={"TX": state(code="OK")})


def test_states_hold_state_rules() -> None:
    with pytest.raises(TypeError):
        table(states={"OK": "Oklahoma"})


def test_a_table_needs_its_sources() -> None:
    # ADR-0004: every table cites the official pages its numbers come from.
    with pytest.raises(ValueError):
        table(sources={})
    with pytest.raises(ValueError):
        table(sources={"federal": ""})


@pytest.mark.parametrize("bad", [True, "2026", D(2026)])
def test_year_is_a_plain_int(bad: Any) -> None:
    with pytest.raises(TypeError):
        table(year=bad)


# --- immutability -------------------------------------------------------------------


def test_mappings_are_read_only_copies() -> None:
    deductions = {S: usd(10_000), J: usd(20_000)}
    sources = {"federal": "https://www.irs.gov/x"}
    built = TaxYearTable(
        year=2030,
        federal=federal(standard_deduction=deductions),
        fica=fica(),
        retirement_deferral_limit=usd(20_000),
        states={"OK": state()},
        sources=sources,
    )
    deductions[S] = usd(1)
    sources["federal"] = "https://example.com"
    assert built.federal.standard_deduction[S] == usd(10_000)
    assert built.sources["federal"] == "https://www.irs.gov/x"
    with pytest.raises(TypeError):
        built.states["TX"] = state(code="TX")  # pyright: ignore[reportIndexIssue]
    with pytest.raises(TypeError):
        built.fica.additional_medicare_threshold[S] = usd(0)  # pyright: ignore[reportIndexIssue]
