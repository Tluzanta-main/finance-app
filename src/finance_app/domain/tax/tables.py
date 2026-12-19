"""Tax-rule data types. Values come from tax_tables/<year>.toml (ADR-0004); no file I/O here.

Each type checks its own invariants when built (rates are Decimal fractions, amounts are
non-negative Money, brackets start at 0 and climb, every filing status is present), so the tax
engine never sees an impossible table, however it was built. Mappings are stored as read-only
copies: one table is shared by the whole app.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from itertools import pairwise
from types import MappingProxyType

from finance_app.domain.models import FilingStatus
from finance_app.domain.money import Money


def _check_rate(rate: Decimal, what: str) -> Decimal:
    if type(rate) is not Decimal:
        raise TypeError(f"{what} must be a Decimal rate, got {type(rate).__name__}")
    if not rate.is_finite() or rate.is_signed() or not 0 <= rate < 1:  # is_signed: no -0
        raise ValueError(f"{what} must be a rate from 0 up to (not including) 1, got {rate}")
    return rate


def _check_amount(amount: Money, what: str) -> Money:
    if type(amount) is not Money:
        raise TypeError(f"{what} must be Money, got {type(amount).__name__}")
    if amount.cents < 0:
        raise ValueError(f"{what} must not be negative, got {amount.to_decimal()}")
    return amount


def _check_brackets(
    brackets: Iterable[Bracket], what: str, *, allow_empty: bool
) -> tuple[Bracket, ...]:
    rows = tuple(brackets)
    for row in rows:
        if type(row) is not Bracket:
            raise TypeError(f"{what} must hold Bracket objects, got {type(row).__name__}")
    if not rows:
        if allow_empty:
            return rows
        raise ValueError(f"{what} needs at least one bracket")
    if rows[0].floor.cents != 0:
        raise ValueError(
            f"{what}: the first bracket must start at 0, not {rows[0].floor.to_decimal()}"
        )
    for lower, upper in pairwise(rows):
        if upper.floor.cents <= lower.floor.cents:
            raise ValueError(
                f"{what}: floors must strictly increase "
                f"({lower.floor.to_decimal()} then {upper.floor.to_decimal()})"
            )
        if upper.rate < lower.rate:
            raise ValueError(
                f"{what}: rates must not go down ({lower.rate} then {upper.rate}); "
                "are two rows swapped?"
            )
    return rows


def _per_status[In, Out](
    mapping: Mapping[FilingStatus, In], what: str, check: Callable[[In, str], Out]
) -> Mapping[FilingStatus, Out]:
    """Exactly one entry per FilingStatus, each checked; returned as a read-only copy."""
    expected = set(FilingStatus)
    given = set(mapping)
    if given != expected:
        missing = sorted(str(s) for s in expected - given)
        extra = sorted(str(s) for s in given - expected)
        raise ValueError(
            f"{what} needs exactly {sorted(map(str, expected))}; "
            f"missing {missing}, unexpected {extra}"
        )
    return MappingProxyType({FilingStatus(s): check(v, f"{what}[{s}]") for s, v in mapping.items()})


def _set(obj: object, name: str, value: object) -> None:
    object.__setattr__(obj, name, value)  # frozen dataclass: store the checked, frozen value


@dataclass(frozen=True, slots=True)
class Bracket:
    """Income at or above `floor` (up to the next bracket's floor) is taxed at `rate`."""

    floor: Money
    rate: Decimal

    def __post_init__(self) -> None:
        _check_amount(self.floor, "bracket floor")
        _check_rate(self.rate, "bracket rate")


@dataclass(frozen=True, slots=True)
class FederalRules:
    standard_deduction: Mapping[FilingStatus, Money]
    brackets: Mapping[FilingStatus, tuple[Bracket, ...]]

    def __post_init__(self) -> None:
        _set(
            self,
            "standard_deduction",
            _per_status(self.standard_deduction, "federal.standard_deduction", _check_amount),
        )
        _set(
            self,
            "brackets",
            _per_status(
                self.brackets,
                "federal.brackets",
                lambda rows, what: _check_brackets(rows, what, allow_empty=False),
            ),
        )


@dataclass(frozen=True, slots=True)
class FicaRules:
    ss_rate: Decimal
    ss_wage_base: Money
    medicare_rate: Decimal
    additional_medicare_rate: Decimal
    additional_medicare_threshold: Mapping[FilingStatus, Money]

    def __post_init__(self) -> None:
        _check_rate(self.ss_rate, "ss_rate")
        _check_amount(self.ss_wage_base, "ss_wage_base")
        _check_rate(self.medicare_rate, "medicare_rate")
        _check_rate(self.additional_medicare_rate, "additional_medicare_rate")
        _set(
            self,
            "additional_medicare_threshold",
            _per_status(
                self.additional_medicare_threshold,
                "fica.additional_medicare.threshold",
                _check_amount,
            ),
        )


@dataclass(frozen=True, slots=True)
class StateRules:
    code: str  # "OK"
    standard_deduction: Mapping[FilingStatus, Money]
    personal_exemption: Money  # per exemption (one per person)
    brackets: Mapping[FilingStatus, tuple[Bracket, ...]]  # empty tuple = no income tax

    def __post_init__(self) -> None:
        code = self.code
        if not (len(code) == 2 and code.isascii() and code.isalpha() and code.isupper()):
            raise ValueError(f"state code must be a two-letter postal code like 'OK', got {code!r}")
        _set(
            self,
            "standard_deduction",
            _per_status(
                self.standard_deduction, f"states.{code}.standard_deduction", _check_amount
            ),
        )
        _check_amount(self.personal_exemption, f"states.{code}.personal_exemption")
        brackets = _per_status(
            self.brackets,
            f"states.{code}.brackets",
            lambda rows, what: _check_brackets(rows, what, allow_empty=True),
        )
        empty = sorted(str(status) for status, rows in brackets.items() if not rows)
        if empty and len(empty) != len(brackets):
            raise ValueError(
                f"states.{code}.brackets: {empty} empty but not the other statuses; empty "
                "brackets mean 'no income tax' and must be empty for every filing status"
            )
        _set(self, "brackets", brackets)


@dataclass(frozen=True, slots=True)
class TaxYearTable:
    year: int
    federal: FederalRules
    fica: FicaRules
    retirement_deferral_limit: Money  # IRS employee 401k limit
    states: Mapping[str, StateRules]
    sources: Mapping[str, str]  # rule name -> official source URL

    def __post_init__(self) -> None:
        if type(self.year) is not int:
            raise TypeError(f"year must be an int, got {type(self.year).__name__}")
        if type(self.federal) is not FederalRules:
            raise TypeError(f"federal must be FederalRules, got {type(self.federal).__name__}")
        if type(self.fica) is not FicaRules:
            raise TypeError(f"fica must be FicaRules, got {type(self.fica).__name__}")
        _check_amount(self.retirement_deferral_limit, "retirement_deferral_limit")
        for key, rules in self.states.items():
            if type(rules) is not StateRules:
                raise TypeError(f"states[{key!r}] must be StateRules, got {type(rules).__name__}")
            if rules.code != key:
                raise ValueError(f"states[{key!r}] holds the rules for {rules.code!r}")
        _set(self, "states", MappingProxyType(dict(self.states)))
        if not self.sources:
            raise ValueError("a tax table needs the official sources of its numbers (ADR-0004)")
        for rule, url in self.sources.items():
            if not (type(rule) is str and rule and type(url) is str and url):
                raise ValueError(f"source for {rule!r} must be a non-empty URL, got {url!r}")
        _set(self, "sources", MappingProxyType(dict(self.sources)))
