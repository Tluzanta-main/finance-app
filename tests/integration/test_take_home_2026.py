"""T03: take-home pay on the real tax_tables/2026.toml, against hand-worked examples.

Every expected amount here was worked out by hand (and re-checked with exact fractions, without
the engine).

MADE-UP HOUSEHOLD (both Roth, Oklahoma): $85,000 at 11% Roth and $62,000 at 6% Roth.
Never put anyone's real salary or bank data in a test.
"""

from decimal import Decimal
from pathlib import Path

import pytest

from finance_app.adapters.tax_tables import TomlTaxTableProvider
from finance_app.domain.models import FilingStatus, RetirementType, UserId
from finance_app.domain.money import Money
from finance_app.domain.tax.engine import (
    HouseholdTaxResult,
    PersonTaxInput,
    TaxBreakdown,
    compute_household_tax,
)
from finance_app.domain.tax.tables import TaxYearTable

TABLES = Path(__file__).resolve().parents[2] / "tax_tables"
S, J = FilingStatus.SINGLE, FilingStatus.MARRIED_JOINT
ROTH, TRAD = RetirementType.ROTH, RetirementType.TRADITIONAL
ME, PARTNER = UserId(1), UserId(2)


def usd(dollars: str | int) -> Money:
    return Money.from_decimal(Decimal(dollars))


def breakdown(*dollars: str | int) -> TaxBreakdown:
    """gross, retirement, federal, state, social_security, medicare, additional_medicare, net."""
    return TaxBreakdown(*(usd(d) for d in dollars))


def one(gross: int, pct: str, kind: RetirementType = ROTH, uid: UserId = ME) -> PersonTaxInput:
    return PersonTaxInput(uid, usd(gross), "OK", Decimal(pct), kind)


@pytest.fixture(scope="module")
def t2026() -> TaxYearTable:
    return TomlTaxTableProvider(TABLES).for_year(2026)


SCENARIO = [one(85_000, "0.11", uid=ME), one(62_000, "0.06", uid=PARTNER)]


# --- the stand-in scenario: single -------------------------------------------------------------


@pytest.fixture(scope="module")
def single(t2026: TaxYearTable) -> HouseholdTaxResult:
    return compute_household_tax(SCENARIO, S, t2026)


def test_scenario_single_me(single: HouseholdTaxResult) -> None:
    assert single.per_person[ME] == breakdown(
        85_000, 9_350, 9_870, "3279.50", 5_270, "1232.50", 0, 55_998
    )


def test_scenario_single_partner(single: HouseholdTaxResult) -> None:
    assert single.per_person[PARTNER] == breakdown(
        62_000, 3_720, 5_260, "2244.50", 3_844, 899, 0, "46032.50"
    )


def test_scenario_single_combined(single: HouseholdTaxResult) -> None:
    assert single.filing_status is S
    assert single.combined == breakdown(
        147_000, 13_070, 15_130, 5_524, 9_114, "2131.50", 0, "102030.50"
    )


def test_scenario_single_monthly(single: HouseholdTaxResult) -> None:
    assert single.per_person[ME].monthly() == breakdown(
        "7083.33", "779.17", "822.50", "273.29", "439.17", "102.71", 0, "4666.49"
    )
    assert single.per_person[PARTNER].monthly() == breakdown(
        "5166.67", 310, "438.33", "187.04", "320.33", "74.92", 0, "3836.05"
    )
    assert single.monthly().combined == breakdown(
        12_250, "1089.17", "1260.83", "460.33", "759.50", "177.63", 0, "8502.54"
    )


# --- the stand-in scenario: married filing jointly -------------------------------------------


@pytest.fixture(scope="module")
def joint(t2026: TaxYearTable) -> HouseholdTaxResult:
    return compute_household_tax(SCENARIO, J, t2026)


def test_scenario_joint_me(joint: HouseholdTaxResult) -> None:
    assert joint.per_person[ME] == breakdown(
        85_000, 9_350, "8488.44", "3194.15", 5_270, "1232.50", 0, "57464.91"
    )


def test_scenario_joint_partner(joint: HouseholdTaxResult) -> None:
    assert joint.per_person[PARTNER] == breakdown(
        62_000, 3_720, "6191.56", "2329.85", 3_844, 899, 0, "45015.59"
    )


def test_scenario_joint_combined(joint: HouseholdTaxResult) -> None:
    assert joint.filing_status is J
    assert joint.combined == breakdown(
        147_000, 13_070, 14_680, 5_524, 9_114, "2131.50", 0, "102480.50"
    )


def test_scenario_joint_monthly(joint: HouseholdTaxResult) -> None:
    assert joint.per_person[ME].monthly() == breakdown(
        "7083.33", "779.17", "707.37", "266.18", "439.17", "102.71", 0, "4788.73"
    )
    assert joint.per_person[PARTNER].monthly() == breakdown(
        "5166.67", 310, "515.96", "194.15", "320.33", "74.92", 0, "3751.31"
    )
    assert joint.monthly().combined == breakdown(
        12_250, "1089.17", "1223.33", "460.33", "759.50", "177.63", 0, "8540.04"
    )


def test_filing_jointly_saves_450_federal_and_nothing_in_oklahoma(
    single: HouseholdTaxResult, joint: HouseholdTaxResult
) -> None:
    assert single.combined.federal - joint.combined.federal == usd(450)
    assert single.combined.state == joint.combined.state  # OK joint brackets are single x 2


# --- edge cases on the 2026 table (03 "Edge cases to keep covered") ----------------------------


def test_income_below_the_federal_standard_deduction(t2026: TaxYearTable) -> None:
    result = compute_household_tax([one(15_000, "0")], S, t2026)
    assert result.combined == breakdown(15_000, 0, 0, "129.50", 930, "217.50", 0, 13_723)


def test_above_the_wage_base_the_medicare_threshold_and_the_401k_cap(
    t2026: TaxYearTable,
) -> None:
    result = compute_household_tax([one(250_000, "0.11")], S, t2026)
    assert result.combined == breakdown(
        250_000, 24_500, 51_304, "10704.50", 11_439, 3_625, 450, "147977.50"
    )


def test_traditional_401k_lowers_federal_and_oklahoma_but_not_fica(t2026: TaxYearTable) -> None:
    result = compute_household_tax([one(85_000, "0.11", TRAD)], S, t2026)
    assert result.combined == breakdown(
        85_000, 9_350, 7_813, "2858.75", 5_270, "1232.50", 0, "58475.75"
    )


def test_joint_additional_medicare_is_not_lowered_by_a_traditional_401k(
    t2026: TaxYearTable,
) -> None:
    # T03 review: $150,000 at 10% traditional + $120,000 Roth, married filing jointly.
    # Medicare wages 270,000 (the 401k doesn't lower FICA): (270,000 - 250,000) x 0.9% = 180.00,
    # split by gross 150 : 120 -> 100.00 / 80.00.
    pair = [one(150_000, "0.10", TRAD, uid=ME), one(120_000, "0", uid=PARTNER)]
    joint = compute_household_tax(pair, J, t2026)
    assert joint.per_person[ME].additional_medicare == usd(100)
    assert joint.per_person[PARTNER].additional_medicare == usd(80)
    assert joint.per_person[ME].medicare == usd(2_175)  # 150,000 x 1.45%


def test_joint_additional_medicare_on_combined_wages(t2026: TaxYearTable) -> None:
    pair = [one(150_000, "0", uid=ME), one(150_000, "0", uid=PARTNER)]
    joint = compute_household_tax(pair, J, t2026)
    each = breakdown(150_000, 0, 24_734, "6204.50", 9_300, 2_175, 225, "107361.50")
    assert dict(joint.per_person) == {ME: each, PARTNER: each}
    single = compute_household_tax(pair, S, t2026)
    assert [p.additional_medicare for p in single.per_person.values()] == [usd(0), usd(0)]
