"""T02: the real tax_tables/*.toml files.

1. Every table file loads, and every number in it sits under a `source` (checked on the raw TOML,
   independent of the loader's schema, so a future section can't slip in unsourced).
2. tax_tables/2026.toml holds the published 2026 numbers. Each check names the document and page it
   comes from, so a human can verify it (T02 is a human gate).
3. Independent oracles: the sources also publish *derived* amounts (tax at each bracket floor, the
   maximum Social Security tax, tax on $95,000). Recomputing those from the TOML's floors and rates
   catches a mistyped floor or rate even when the pinned value was mistyped the same way.
"""

import tomllib
from decimal import ROUND_DOWN, Decimal
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from finance_app.adapters.tax_tables import TomlTaxTableProvider
from finance_app.domain.models import FilingStatus
from finance_app.domain.money import Money
from finance_app.domain.tax.tables import Bracket, TaxYearTable

ROOT = Path(__file__).resolve().parents[3]
TABLES = ROOT / "tax_tables"
TABLE_FILES = sorted(TABLES.glob("*.toml"))
S, J = FilingStatus.SINGLE, FilingStatus.MARRIED_JOINT
D = Decimal

REV_PROC_2025_32 = "https://www.irs.gov/pub/irs-drop/rp-25-32.pdf"
PUB_15_2026 = "https://www.irs.gov/pub/irs-prior/p15--2026.pdf"
ADDITIONAL_MEDICARE_QA = (
    "https://www.irs.gov/businesses/small-businesses-self-employed/"
    "questions-and-answers-for-the-additional-medicare-tax"
)
IRS_401K_LIMITS = (
    "https://www.irs.gov/retirement-plans/plan-participant-employee/"
    "retirement-topics-401k-and-profit-sharing-plan-contribution-limits"
)
OTC_511_PACKET = (
    "https://oklahoma.gov/content/dam/ok/en/tax/documents/forms/individuals/current/511-Pkt.pdf"
)
OTC_ELF_HANDBOOK = (
    "https://oklahoma.gov/content/dam/ok/en/tax/documents/resources/publications/"
    "software-developers/2026OTC-ELFHandbook.pdf"
)


def usd(dollars: int) -> Money:
    return Money(dollars * 100)


def tax_on(income: Decimal, brackets: tuple[Bracket, ...]) -> Decimal:
    """Exact progressive tax in dollars. A test oracle only; the engine is T03."""
    total = D(0)
    for i, bracket in enumerate(brackets):
        low = bracket.floor.to_decimal()
        high = brackets[i + 1].floor.to_decimal() if i + 1 < len(brackets) else income
        if income > low:
            total += (min(income, high) - low) * bracket.rate
    return total


@pytest.fixture(scope="module")
def t2026() -> TaxYearTable:
    return TomlTaxTableProvider(TABLES).for_year(2026)


# --- 1. every table file -------------------------------------------------------------------


def test_there_is_at_least_one_table() -> None:
    assert [p.name for p in TABLE_FILES], "no tax_tables/*.toml found"
    assert (TABLES / "2026.toml") in TABLE_FILES


@pytest.mark.parametrize("path", TABLE_FILES, ids=lambda p: p.name)
def test_every_table_file_loads(path: Path) -> None:
    table = TomlTaxTableProvider(TABLES).for_year(int(path.stem))
    assert table.year == int(path.stem)


def _unsourced_numbers(node: object, where: str, sourced: bool) -> list[str]:
    """Paths of numbers with no `source` in their own table or any table above them."""
    if isinstance(node, dict):
        table: dict[str, object] = node  # pyright: ignore[reportUnknownVariableType]
        sourced = sourced or "source" in table
        return [
            p
            for key, value in table.items()
            for p in _unsourced_numbers(value, f"{where}.{key}" if where else key, sourced)
        ]
    if isinstance(node, list):
        items: list[object] = node  # pyright: ignore[reportUnknownVariableType]
        return [
            p for i, v in enumerate(items) for p in _unsourced_numbers(v, f"{where}[{i}]", sourced)
        ]
    is_number = isinstance(node, int | Decimal) and not isinstance(node, bool)
    return [where] if is_number and not sourced and where != "year" else []


def _number_paths(node: object, where: str = "") -> set[str]:
    """Every number's dotted path, e.g. 'federal.brackets.single[6].rate' (not `year`)."""
    if isinstance(node, dict):
        table: dict[str, object] = node  # pyright: ignore[reportUnknownVariableType]
        return {
            p for k, v in table.items() for p in _number_paths(v, f"{where}.{k}" if where else k)
        }
    if isinstance(node, list):
        items: list[object] = node  # pyright: ignore[reportUnknownVariableType]
        return {p for i, v in enumerate(items) for p in _number_paths(v, f"{where}[{i}]")}
    is_number = isinstance(node, int | Decimal) and not isinstance(node, bool)
    return {where} if is_number and where != "year" else set()


def _rows(prefix: str, count: int, fields: tuple[str, ...]) -> set[str]:
    return {
        f"{prefix}.{status}[{i}].{field}"
        for status in ("single", "married_joint")
        for i in range(count)
        for field in fields
    }


# Numbers an oracle test recomputes from published amounts (section 3 below).
ORACLE_COVERED_2026 = (
    _rows("federal.brackets", 7, ("floor",))
    | _rows("federal.brackets", 6, ("rate",))  # tax at the last floor never uses the top rate
    | _rows("states.OK.brackets", 4, ("floor", "rate"))  # $95,000 worksheet reaches the top rate
)
# Numbers only the pinned tests hold: the owner's check against the source is the only check.
PINNED_ONLY_2026 = {
    "federal.standard_deduction.single",
    "federal.standard_deduction.married_joint",
    "federal.brackets.single[6].rate",
    "federal.brackets.married_joint[6].rate",
    "fica.social_security.rate",  # the $11,439 check uses an SSA figure that wasn't fetched
    "fica.social_security.wage_base",
    "fica.medicare.rate",
    "fica.additional_medicare.rate",
    "fica.additional_medicare.threshold.single",
    "fica.additional_medicare.threshold.married_joint",
    "retirement.employee_deferral_limit",
    "states.OK.standard_deduction.single",
    "states.OK.standard_deduction.married_joint",
    "states.OK.personal_exemption.amount",
}


def test_every_2026_number_is_oracle_covered_or_listed_as_human_check_only() -> None:
    # T02 review: the PINNED_ONLY numbers are "human check only", so a new
    # number must be placed in one list or the other.
    with (TABLES / "2026.toml").open("rb") as f:
        paths = _number_paths(tomllib.load(f, parse_float=Decimal))
    assert not ORACLE_COVERED_2026 & PINNED_ONLY_2026
    assert paths == ORACLE_COVERED_2026 | PINNED_ONLY_2026


@pytest.mark.parametrize("path", TABLE_FILES, ids=lambda p: p.name)
def test_every_number_has_a_source(path: Path) -> None:
    with path.open("rb") as f:
        raw = tomllib.load(f, parse_float=Decimal)
    assert _unsourced_numbers(raw, "", sourced=False) == []


def test_the_unsourced_number_walker_finds_unsourced_numbers() -> None:
    raw = {
        "year": 2026,
        "a": {"source": "x", "n": 1, "sub": {"m": 2}},
        "b": {"rows": [{"r": D(1)}]},
    }
    assert _unsourced_numbers(raw, "", sourced=False) == ["b.rows[0].r"]


@pytest.mark.parametrize("path", TABLE_FILES, ids=lambda p: p.name)
def test_every_source_is_an_official_https_gov_page(path: Path) -> None:
    table = TomlTaxTableProvider(TABLES).for_year(int(path.stem))
    for rule, url in table.sources.items():
        parts = urlsplit(url)
        assert parts.scheme == "https", (rule, url)
        assert (parts.hostname or "").endswith(".gov"), (rule, url)


# --- 2. the 2026 numbers, each with its source ---------------------------------------------


def test_2026_sources(t2026: TaxYearTable) -> None:
    assert dict(t2026.sources) == {
        "federal.standard_deduction": REV_PROC_2025_32,
        "federal.brackets": REV_PROC_2025_32,
        "fica.social_security": PUB_15_2026,
        "fica.medicare": PUB_15_2026,
        "fica.additional_medicare": ADDITIONAL_MEDICARE_QA,
        "retirement": IRS_401K_LIMITS,
        "states.OK.standard_deduction": OTC_511_PACKET,
        "states.OK.personal_exemption": OTC_511_PACKET,
        "states.OK.brackets": OTC_ELF_HANDBOOK,
    }


def test_2026_federal_standard_deduction(t2026: TaxYearTable) -> None:
    # Rev. Proc. 2025-32 sec. 4.14(1), PDF p. 18.
    assert t2026.federal.standard_deduction == {S: usd(16_100), J: usd(32_200)}


def test_2026_federal_brackets(t2026: TaxYearTable) -> None:
    # Rev. Proc. 2025-32 sec. 4.01: Table 3 unmarried (PDF p. 11), Table 1 joint (PDF p. 10).
    rates = [D("0.10"), D("0.12"), D("0.22"), D("0.24"), D("0.32"), D("0.35"), D("0.37")]
    single = [0, 12_400, 50_400, 105_700, 201_775, 256_225, 640_600]
    joint = [0, 24_800, 100_800, 211_400, 403_550, 512_450, 768_700]
    assert t2026.federal.brackets[S] == tuple(
        Bracket(usd(f), r) for f, r in zip(single, rates, strict=True)
    )
    assert t2026.federal.brackets[J] == tuple(
        Bracket(usd(f), r) for f, r in zip(joint, rates, strict=True)
    )


def test_2026_fica(t2026: TaxYearTable) -> None:
    fica = t2026.fica
    # IRS Pub. 15 (2026), sec. 9 "Tax rates and the social security wage base limit", PDF p. 29.
    assert fica.ss_rate == D("0.062")
    assert fica.ss_wage_base == usd(184_500)
    assert fica.medicare_rate == D("0.0145")
    # IRS Q&A for the Additional Medicare Tax: "The rate is 0.9 percent." + threshold table.
    assert fica.additional_medicare_rate == D("0.009")
    assert fica.additional_medicare_threshold == {S: usd(200_000), J: usd(250_000)}


def test_2026_401k_limit(t2026: TaxYearTable) -> None:
    # IRS 401(k) contribution limits page: "$24,500 in 2026"; also IR-2025-111.
    assert t2026.retirement_deferral_limit == usd(24_500)


def test_2026_oklahoma(t2026: TaxYearTable) -> None:
    ok = t2026.states["OK"]
    assert list(t2026.states) == ["OK"]
    # OTC 2026 Form 511 packet, line 10 and line 11 instructions, PDF p. 10.
    assert ok.standard_deduction == {S: usd(6_350), J: usd(12_700)}
    assert ok.personal_exemption == usd(1_000)
    # OTC Electronic Filer Handbook TY2026, "HB 2764 ... Tax Brackets 2026", PDF p. 6.
    rates = [D(0), D("0.025"), D("0.035"), D("0.045")]
    assert ok.brackets[S] == tuple(
        Bracket(usd(f), r) for f, r in zip([0, 3_750, 4_900, 7_200], rates, strict=True)
    )
    assert ok.brackets[J] == tuple(
        Bracket(usd(f), r) for f, r in zip([0, 7_500, 9_800, 14_400], rates, strict=True)
    )


# --- 3. independent oracles: amounts the sources publish ------------------------------------


@pytest.mark.parametrize(
    ("status", "published"),
    [
        # "The Tax Is: $X plus N% of the excess over $floor", Rev. Proc. 2025-32 Tables 3 and 1.
        (S, ["0", "1240", "5800", "17966", "41024", "58448", "192979.25"]),
        (J, ["0", "2480", "11600", "35932", "82048", "116896", "206583.50"]),
    ],
)
def test_federal_tax_at_each_floor_matches_rev_proc(
    t2026: TaxYearTable, status: FilingStatus, published: list[str]
) -> None:
    brackets = t2026.federal.brackets[status]
    computed = [tax_on(b.floor.to_decimal(), brackets) for b in brackets]
    assert computed == [D(p) for p in published]


@pytest.mark.parametrize(
    ("status", "published"),
    [
        # "Pay" column of the OTC ELF Handbook TY2026 bracket tables, PDF p. 6.
        (S, ["0", "0", "28.75", "109.25"]),
        (J, ["0", "0", "57.50", "218.50"]),
    ],
)
def test_oklahoma_tax_at_each_floor_matches_otc(
    t2026: TaxYearTable, status: FilingStatus, published: list[str]
) -> None:
    brackets = t2026.states["OK"].brackets[status]
    assert [tax_on(b.floor.to_decimal(), brackets) for b in brackets] == [D(p) for p in published]


def test_oklahoma_tax_on_95000_matches_the_form_511_worksheet(t2026: TaxYearTable) -> None:
    # Form 511 packet PDF p. 35 prints whole dollars: "Tax on $95,000: 4,060" (single) and
    # "3,845" (joint, married filing joint / head of household). The worksheet drops the cents
    # (3,845.50 -> 3,845), so compare with the cents truncated.
    ok = t2026.states["OK"]
    single = tax_on(D(95_000), ok.brackets[S])
    joint = tax_on(D(95_000), ok.brackets[J])
    assert single.to_integral_value(rounding=ROUND_DOWN) == D(4_060)
    assert joint.to_integral_value(rounding=ROUND_DOWN) == D(3_845)
    # Regression pin only (worked out from the TOML, not printed in the source):
    assert (single, joint) == (D("4060.25"), D("3845.50"))


def test_maximum_social_security_tax_is_11439(t2026: TaxYearTable) -> None:
    # SSA publishes the 2026 maximum employee OASDI tax as $11,439.00 (SSA EFW2 TY2026,
    # https://www.ssa.gov/employer/efw/26efw2.pdf). ssa.gov refused automated fetches, so this
    # figure is for the human check; 184,500 x 6.2% = 11,439 exactly.
    fica = t2026.fica
    assert fica.ss_wage_base.scale(fica.ss_rate) == usd(11_439)
