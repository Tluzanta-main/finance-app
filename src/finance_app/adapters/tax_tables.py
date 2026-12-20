"""Load tax_tables/<year>.toml into domain TaxYearTable objects (ADR-0004).

The file is read strictly, so a typo fails loudly instead of becoming a tax number:
- every section needs `source`, an https:// URL on a .gov site that states its numbers
  (a plain host name: no userinfo, backslashes, spaces or malformed labels);
- unknown and missing keys are errors (a misspelled `maried_joint` is not silently ignored);
- amounts are TOML integers or decimals in whole cents; table data is never rounded;
- numbers are parsed as Decimal (`parse_float=Decimal`, money lint MONEY009), never float.
Range checks (rates in [0, 1), climbing brackets, ...) live in the domain types.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import cast
from urllib.parse import urlsplit

from finance_app.domain.models import FilingStatus
from finance_app.domain.money import Money
from finance_app.domain.tax.tables import (
    Bracket,
    FederalRules,
    FicaRules,
    StateRules,
    TaxYearTable,
)

_STATUS_KEYS = frozenset(str(status) for status in FilingStatus)
# One DNS label: letters, digits and inner hyphens (urlsplit lowercases the host).
_HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?")
_SOURCE_HINT = "the official https://….gov page that states these numbers (ADR-0004)"


class _TableError(ValueError):
    """A ValueError that already says which file and key it is about."""


def _table(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"expected a table, got {type(value).__name__}")
    return cast("dict[str, object]", value)


def _array(value: object) -> list[object]:
    if not isinstance(value, list):
        raise ValueError(f"expected an array, got {type(value).__name__}")
    return cast("list[object]", value)


def _number(value: object) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, int | Decimal):
        raise ValueError(f"expected a number, got {value!r}")
    number = Decimal(value) if isinstance(value, int) else value
    if not number.is_finite():
        raise ValueError(f"expected a finite number, got {number}")
    return number


def _amount(value: object) -> Money:
    dollars = _number(value)
    money = Money.from_decimal(dollars)
    if money.to_decimal() != dollars:
        raise ValueError(f"{dollars} has fractional cents; table amounts must be whole cents")
    if money.cents < 0:
        raise ValueError(f"amounts must not be negative, got {dollars}")
    return money


def _rate(value: object) -> Decimal:
    rate = _number(value)
    if rate.is_signed() or not 0 <= rate < 1:  # is_signed also rejects -0.0
        raise ValueError(f"rates are fractions from 0 up to (not including) 1, got {rate}")
    return rate


def _check_source(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError(f"`source` must be a string: {_SOURCE_HINT}")
    parts = urlsplit(value)
    labels = (parts.hostname or "").split(".")
    official = (
        len(labels) >= 2
        and all(_HOST_LABEL.fullmatch(label) for label in labels)
        and labels[-1] == "gov"
        # A browser reads `\` as `/`, and userinfo (`user@`) hides the real host from a reader.
        and "\\" not in value
        and "@" not in parts.netloc
    )
    if parts.scheme != "https" or not official:
        raise ValueError(f"`source` {value!r} is not {_SOURCE_HINT}")
    return value


class _Reader:
    """Walks one parsed file, adding the file name and key path to every error."""

    def __init__(self, path: Path) -> None:
        self.name = path.name
        self.sources: dict[str, str] = {}

    @contextmanager
    def at(self, where: str) -> Generator[None]:
        try:
            yield
        except _TableError:
            raise
        except (TypeError, ValueError) as error:
            raise _TableError(f"{self.name}: {where}: {error}") from error

    def keys(self, table: dict[str, object], where: str, expected: set[str]) -> None:
        missing = sorted(expected - table.keys())
        unknown = sorted(table.keys() - expected)
        if missing or unknown:
            raise _TableError(
                f"{self.name}: {where}: missing keys {missing}, unknown keys {unknown} "
                f"(expected exactly {sorted(expected)})"
            )

    def child(self, parent: dict[str, object], key: str, where: str) -> dict[str, object]:
        with self.at(where):
            return _table(parent[key])

    def section(
        self, parent: dict[str, object], key: str, where: str, expected: set[str]
    ) -> dict[str, object]:
        """A table that holds numbers: it must cite its `source`."""
        table = self.child(parent, key, where)
        if "source" not in table:
            raise _TableError(f"{self.name}: {where}: needs `source`, {_SOURCE_HINT}")
        with self.at(f"{where}.source"):
            self.sources[where] = _check_source(table["source"])
        self.keys(table, where, expected | {"source"})
        return table

    def amount(self, table: dict[str, object], key: str, where: str) -> Money:
        with self.at(f"{where}.{key}"):
            return _amount(table[key])

    def rate(self, table: dict[str, object], key: str, where: str) -> Decimal:
        with self.at(f"{where}.{key}"):
            return _rate(table[key])

    def amounts_by_status(self, table: dict[str, object], where: str) -> dict[FilingStatus, Money]:
        return {FilingStatus(key): self.amount(table, key, where) for key in sorted(_STATUS_KEYS)}

    def brackets(
        self, table: dict[str, object], where: str
    ) -> dict[FilingStatus, tuple[Bracket, ...]]:
        result: dict[FilingStatus, tuple[Bracket, ...]] = {}
        for key in sorted(_STATUS_KEYS):
            rows: list[Bracket] = []
            with self.at(f"{where}.{key}"):
                items = _array(table[key])
            for i, item in enumerate(items):
                row_where = f"{where}.{key}[{i}]"
                with self.at(row_where):
                    row = _table(item)
                self.keys(row, row_where, {"floor", "rate"})
                floor = self.amount(row, "floor", row_where)
                rate = self.rate(row, "rate", row_where)
                with self.at(row_where):
                    rows.append(Bracket(floor, rate))
            result[FilingStatus(key)] = tuple(rows)
        return result


def _parse(path: Path, year: int, data: Mapping[str, object]) -> TaxYearTable:
    r = _Reader(path)
    top = dict(data)
    r.keys(top, "top level", {"year", "federal", "fica", "retirement", "states"})
    if type(top["year"]) is not int or top["year"] != year:
        raise _TableError(f"{r.name}: year: is {top['year']!r}, but the file name says {year}")

    federal = r.child(top, "federal", "federal")
    r.keys(federal, "federal", {"standard_deduction", "brackets"})
    where = "federal.standard_deduction"
    federal_deduction = r.amounts_by_status(
        r.section(federal, "standard_deduction", where, set(_STATUS_KEYS)), where
    )
    where = "federal.brackets"
    federal_brackets = r.brackets(r.section(federal, "brackets", where, set(_STATUS_KEYS)), where)
    with r.at("federal"):
        federal_rules = FederalRules(federal_deduction, federal_brackets)

    fica = r.child(top, "fica", "fica")
    r.keys(fica, "fica", {"social_security", "medicare", "additional_medicare"})
    where = "fica.social_security"
    social_security = r.section(fica, "social_security", where, {"rate", "wage_base"})
    ss_rate = r.rate(social_security, "rate", where)
    ss_wage_base = r.amount(social_security, "wage_base", where)
    where = "fica.medicare"
    medicare_rate = r.rate(r.section(fica, "medicare", where, {"rate"}), "rate", where)
    where = "fica.additional_medicare"
    additional = r.section(fica, "additional_medicare", where, {"rate", "threshold"})
    additional_rate = r.rate(additional, "rate", where)
    threshold = r.child(additional, "threshold", f"{where}.threshold")
    r.keys(threshold, f"{where}.threshold", set(_STATUS_KEYS))
    additional_threshold = r.amounts_by_status(threshold, f"{where}.threshold")
    with r.at("fica"):
        fica_rules = FicaRules(
            ss_rate, ss_wage_base, medicare_rate, additional_rate, additional_threshold
        )

    where = "retirement"
    retirement = r.section(top, "retirement", where, {"employee_deferral_limit"})
    deferral_limit = r.amount(retirement, "employee_deferral_limit", where)

    states: dict[str, StateRules] = {}
    for code, value in r.child(top, "states", "states").items():
        base = f"states.{code}"
        with r.at(base):
            state = _table(value)
        r.keys(state, base, {"standard_deduction", "personal_exemption", "brackets"})
        where = f"{base}.standard_deduction"
        deduction = r.amounts_by_status(
            r.section(state, "standard_deduction", where, set(_STATUS_KEYS)), where
        )
        where = f"{base}.personal_exemption"
        exemption = r.amount(
            r.section(state, "personal_exemption", where, {"amount"}), "amount", where
        )
        where = f"{base}.brackets"
        state_brackets = r.brackets(r.section(state, "brackets", where, set(_STATUS_KEYS)), where)
        with r.at(base):
            states[code] = StateRules(code, deduction, exemption, state_brackets)

    with r.at("table"):
        return TaxYearTable(year, federal_rules, fica_rules, deferral_limit, states, r.sources)


class TomlTaxTableProvider:
    """Implements domain.ports.TaxTableProvider."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def for_year(self, year: int) -> TaxYearTable:
        """Raises FileNotFoundError if the year has no table, ValueError if it is malformed."""
        path = self._directory / f"{year}.toml"
        with path.open("rb") as file:
            try:
                data = tomllib.load(file, parse_float=Decimal)
            except tomllib.TOMLDecodeError as error:
                raise ValueError(f"{path.name}: not valid TOML: {error}") from error
        return _parse(path, year, data)
