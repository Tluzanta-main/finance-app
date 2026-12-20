"""T02: TomlTaxTableProvider reads tax_tables/<year>.toml strictly (ADR-0004).

A typo in a tax table must fail loudly instead of becoming a tax number, so the loader rejects
unknown and missing keys, unsourced sections, non-official sources, floats-by-accident and
fractional cents. The numbers below are made up (year 2030); the real file is tested in
test_tax_table_files.py.
"""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from finance_app.adapters.tax_tables import TomlTaxTableProvider
from finance_app.domain.models import FilingStatus
from finance_app.domain.money import Money
from finance_app.domain.tax.tables import Bracket, TaxYearTable

S, J = FilingStatus.SINGLE, FilingStatus.MARRIED_JOINT
IRS = "https://www.irs.gov/example"
OTC = "https://oklahoma.gov/example"

VALID = f"""
year = 2030

[federal.standard_deduction]
source = "{IRS}"
single = 10000
married_joint = 20000

[federal.brackets]
source = "{IRS}"
single = [
    {{ floor = 0, rate = 0.10 }},
    {{ floor = 10000, rate = 0.20 }},
]
married_joint = [
    {{ floor = 0, rate = 0.10 }},
    {{ floor = 20000, rate = 0.20 }},
]

[fica.social_security]
source = "{IRS}"
rate = 0.062
wage_base = 100000

[fica.medicare]
source = "{IRS}"
rate = 0.0145

[fica.additional_medicare]
source = "{IRS}"
rate = 0.009

[fica.additional_medicare.threshold]
single = 200000
married_joint = 250000

[retirement]
source = "{IRS}"
employee_deferral_limit = 20000

[states.OK.standard_deduction]
source = "{OTC}"
single = 5000.50
married_joint = 10000

[states.OK.personal_exemption]
source = "{OTC}"
amount = 1000

[states.OK.brackets]
source = "{OTC}"
single = [
    {{ floor = 0, rate = 0 }},
    {{ floor = 3000, rate = 0.045 }},
]
married_joint = [
    {{ floor = 0, rate = 0.0 }},
    {{ floor = 6000, rate = 0.045 }},
]
"""


def _load(
    tmp_path: Path, text: str = VALID, year: int = 2030, name: str = "2030.toml"
) -> TaxYearTable:
    (tmp_path / name).write_text(text, encoding="utf-8")
    return TomlTaxTableProvider(tmp_path).for_year(year)


def _replace(old: str, new: str, text: str = VALID) -> str:
    assert text.count(old) == 1, f"fixture edit must be unambiguous: {old!r}"
    return text.replace(old, new)


def usd(dollars: int) -> Money:
    return Money(dollars * 100)


# --- happy path ----------------------------------------------------------------------


def test_loads_every_section_into_domain_types(tmp_path: Path) -> None:
    t = _load(tmp_path)
    assert t.year == 2030
    assert t.federal.standard_deduction == {S: usd(10_000), J: usd(20_000)}
    assert t.federal.brackets[J] == (
        Bracket(usd(0), Decimal("0.10")),
        Bracket(usd(20_000), Decimal("0.20")),
    )
    assert t.fica.ss_wage_base == usd(100_000)
    assert t.fica.additional_medicare_threshold == {S: usd(200_000), J: usd(250_000)}
    assert t.retirement_deferral_limit == usd(20_000)
    ok = t.states["OK"]
    assert ok.code == "OK"
    assert ok.standard_deduction[S] == Money(500_050)  # cents survive: 5000.50
    assert ok.personal_exemption == usd(1_000)
    assert ok.brackets[S][0].rate == 0


def test_rates_are_exact_decimals_not_floats(tmp_path: Path) -> None:
    # float('0.062') is 0.06200000000000000122...; parse_float=Decimal keeps it exact.
    fica = _load(tmp_path).fica
    assert str(fica.ss_rate) == "0.062"
    assert str(fica.medicare_rate) == "0.0145"
    assert str(fica.additional_medicare_rate) == "0.009"
    assert all(type(r) is Decimal for r in (fica.ss_rate, fica.medicare_rate))


def test_sources_name_every_section(tmp_path: Path) -> None:
    assert dict(_load(tmp_path).sources) == {
        "federal.standard_deduction": IRS,
        "federal.brackets": IRS,
        "fica.social_security": IRS,
        "fica.medicare": IRS,
        "fica.additional_medicare": IRS,
        "retirement": IRS,
        "states.OK.standard_deduction": OTC,
        "states.OK.personal_exemption": OTC,
        "states.OK.brackets": OTC,
    }


def test_a_state_with_no_income_tax(tmp_path: Path) -> None:
    text = (
        VALID
        + """
[states.TX.standard_deduction]
source = "https://comptroller.texas.gov/x"
single = 0
married_joint = 0

[states.TX.personal_exemption]
source = "https://comptroller.texas.gov/x"
amount = 0

[states.TX.brackets]
source = "https://comptroller.texas.gov/x"
single = []
married_joint = []
"""
    )
    tx = _load(tmp_path, text).states["TX"]
    assert tx.brackets == {S: (), J: ()}


# --- file and year --------------------------------------------------------------------


def test_missing_year_raises_file_not_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        TomlTaxTableProvider(tmp_path).for_year(2031)


def test_year_inside_the_file_must_match_its_name(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"2031\.toml: year"):
        _load(tmp_path, VALID, year=2031, name="2031.toml")


def test_year_must_be_an_int(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="year"):
        _load(tmp_path, _replace("year = 2030", 'year = "2030"'))


def test_invalid_toml_is_a_value_error_naming_the_file(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"2030\.toml"):
        _load(tmp_path, VALID + "\nthis is not toml\n")


# --- strict schema --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("old", "new", "where"),
    [
        ("married_joint = 20000\n", "maried_joint = 20000\n", "federal.standard_deduction"),
        ("rate = 0.0145\n", "rate = 0.0145\nextra = 1\n", "fica.medicare"),
        ("year = 2030\n", "year = 2030\nlocal = 1\n", "top level"),
        ("[retirement]", "[retirment]", "top level"),
        ("{ floor = 10000, rate = 0.20 }", "{ floor = 10000, rat = 0.20 }", "federal.brackets"),
        # T02 review: the threshold table and each state table check their keys too
        (
            "single = 200000\n",
            "single = 200000\nhead_of_household = 200000\n",
            r"fica\.additional_medicare\.threshold",
        ),
        (
            "[states.OK.personal_exemption]",
            f'[states.OK.local_tax]\nsource = "{OTC}"\nrate = 0.01\n\n'
            "[states.OK.personal_exemption]",
            r"states\.OK",
        ),
    ],
)
def test_unknown_or_misspelled_keys_are_rejected(
    tmp_path: Path, old: str, new: str, where: str
) -> None:
    with pytest.raises(ValueError, match=where):
        _load(tmp_path, _replace(old, new))


@pytest.mark.parametrize(
    ("old", "where"),
    [
        ("wage_base = 100000\n", "fica.social_security"),
        ("employee_deferral_limit = 20000\n", "retirement"),
        ("amount = 1000\n", "states.OK.personal_exemption"),
    ],
)
def test_missing_keys_are_rejected(tmp_path: Path, old: str, where: str) -> None:
    with pytest.raises(ValueError, match=where):
        _load(tmp_path, _replace(old, ""))


def test_missing_section_is_rejected(tmp_path: Path) -> None:
    text = _replace(
        f'[fica.medicare]\nsource = "{IRS}"\nrate = 0.0145\n',
        "",
    )
    with pytest.raises(ValueError, match="fica"):
        _load(tmp_path, text)


def test_a_section_must_be_a_table(tmp_path: Path) -> None:
    text = _replace(f'[retirement]\nsource = "{IRS}"\nemployee_deferral_limit = 20000\n', "")
    text = _replace("year = 2030\n", "year = 2030\nretirement = 5\n", text)
    with pytest.raises(ValueError, match="retirement"):
        _load(tmp_path, text)


# --- sources (ADR-0004: every number has an official source URL) ------------------------


def test_every_section_needs_a_source(tmp_path: Path) -> None:
    text = _replace(f'[fica.social_security]\nsource = "{IRS}"\n', "[fica.social_security]\n")
    with pytest.raises(ValueError, match=r"fica\.social_security.*source"):
        _load(tmp_path, text)


@pytest.mark.parametrize(
    "url",
    [
        "http://www.irs.gov/insecure",  # not https
        "https://taxfoundation.org/brackets",  # not a government site
        "https://www.irs.gov.example.com/fake",  # .gov only as a subdomain
        "irs.gov",  # not a URL
        "",
        "https://.gov",  # T02 review: empty label before .gov
        "https://irs..gov/x",
        # T02 finding #3 (T03): hosts that are not a plain gov host name
        "https://evil.com\\.gov/x",  # browsers read \\ as /: the host is evil.com
        "https://evil.com\\@irs.gov/x",
        "https://evil com.gov/x",  # whitespace in the host
        "https://-.gov",  # a label can't start or end with a hyphen
        "https://user:pw@irs.gov/x",  # userinfo can hide the real host from a reader
    ],
)
def test_sources_must_be_official_https_gov_urls(tmp_path: Path, url: str) -> None:
    # json.dumps escapes the URL as a TOML basic string, so a backslash reaches the loader
    text = _replace(f'[retirement]\nsource = "{IRS}"', f"[retirement]\nsource = {json.dumps(url)}")
    with pytest.raises(ValueError, match=r"retirement.*source"):
        _load(tmp_path, text)


def test_source_must_be_a_string(tmp_path: Path) -> None:
    text = _replace(f'[retirement]\nsource = "{IRS}"', "[retirement]\nsource = 1")
    with pytest.raises(ValueError, match="retirement"):
        _load(tmp_path, text)


# --- amounts and rates ----------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        "20000.005",  # fractional cents: the loader never rounds table data
        '"20000"',  # string
        "true",  # bool
        "-1",  # negative
        "nan",
        "inf",
        "[20000]",
    ],
)
def test_amounts_must_be_whole_cents_and_not_negative(tmp_path: Path, value: str) -> None:
    text = _replace("employee_deferral_limit = 20000", f"employee_deferral_limit = {value}")
    with pytest.raises(ValueError, match="retirement"):
        _load(tmp_path, text)


@pytest.mark.parametrize(
    "value",
    ['"0.062"', "1.5", "1", "-0.01", "nan", "inf", "true", "-0.0"],  # -0.0: T02 review
)
def test_rates_must_be_fractions_from_zero_to_one(tmp_path: Path, value: str) -> None:
    text = _replace("rate = 0.062", f"rate = {value}")
    with pytest.raises(ValueError, match=r"fica\.social_security"):
        _load(tmp_path, text)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("{ floor = 10000, rate = 0.20 }", "{ floor = 0, rate = 0.20 }"),  # repeated floor
        (
            "{ floor = 0, rate = 0.10 },\n    { floor = 10000",
            "{ floor = 5, rate = 0.10 },\n    { floor = 10000",
        ),
        ("{ floor = 10000, rate = 0.20 }", "{ floor = 10000, rate = 0.05 }"),  # rate drops
    ],
)
def test_bracket_problems_name_the_section(tmp_path: Path, old: str, new: str) -> None:
    with pytest.raises(ValueError, match=r"federal\.brackets"):
        _load(tmp_path, _replace(old, new))


def test_brackets_must_be_an_array_of_tables(tmp_path: Path) -> None:
    text = _replace(
        "married_joint = [\n    { floor = 0, rate = 0.0 },\n    { floor = 6000, rate = 0.045 },\n]",
        "married_joint = [0, 0.045]",
    )
    with pytest.raises(ValueError, match=r"states\.OK\.brackets"):
        _load(tmp_path, text)


def test_no_income_tax_must_hold_for_both_filing_statuses(tmp_path: Path) -> None:
    # T02 review: `married_joint = []` beside filled single brackets would zero MFJ state tax.
    text = _replace(
        "married_joint = [\n    { floor = 0, rate = 0.0 },\n    { floor = 6000, rate = 0.045 },\n]",
        "married_joint = []",
    )
    with pytest.raises(ValueError, match=r"states\.OK"):
        _load(tmp_path, text)


def test_state_key_must_be_a_postal_code(tmp_path: Path) -> None:
    text = VALID.replace("[states.OK.", "[states.Oklahoma.")
    with pytest.raises(ValueError, match="Oklahoma"):
        _load(tmp_path, text)


def test_errors_say_where_and_what(tmp_path: Path) -> None:
    text = _replace("employee_deferral_limit = 20000", "employee_deferral_limit = 20000.001")
    with pytest.raises(ValueError) as caught:
        _load(tmp_path, text)
    message = str(caught.value)
    assert "2030.toml" in message
    assert "retirement.employee_deferral_limit" in message
    assert "cent" in message
