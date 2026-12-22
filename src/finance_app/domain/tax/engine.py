"""Salary -> take-home pay. Pure functions; results are estimates.

Every rate, bracket and limit comes from the TaxYearTable (ADR-0004); this module holds no tax
numbers (test_engine_has_no_tax_numbers). Amounts are Money; each tax is computed exactly and
rounded once, ROUND_HALF_UP to the cent (ADR-0003).

Estimates: standard deduction, wages only, no credits. The formula is applied to the exact
taxable income; the IRS and OTC tax *tables* for incomes under $100,000 use $50 rows, so a filed
return can differ by a few dollars.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, fields
from decimal import MAX_PREC, ROUND_HALF_UP, Context, Decimal, Inexact, InvalidOperation, Overflow
from itertools import pairwise
from types import MappingProxyType

from finance_app.domain.models import FilingStatus, RetirementType, UserId
from finance_app.domain.money import ZERO, Money
from finance_app.domain.tax.tables import Bracket, FicaRules, StateRules, TaxYearTable

# Exact Decimal arithmetic for tax sums: any result that would need rounding raises instead, so
# the only rounding is Money.from_decimal's, once, at the end. Independent of the caller's context.
_EXACT = Context(prec=MAX_PREC, rounding=ROUND_HALF_UP, traps=[Inexact, InvalidOperation, Overflow])


def _check_money(value: Money, what: str) -> Money:
    if type(value) is not Money:
        raise TypeError(f"{what} must be Money, got {type(value).__name__}")
    if value.cents < 0:
        raise ValueError(f"{what} must not be negative, got {value.to_decimal()}")
    return value


def _check_fraction(value: Decimal, what: str) -> Decimal:
    if type(value) is not Decimal:
        raise TypeError(f"{what} must be a Decimal (0.11 means 11%), got {type(value).__name__}")
    if not value.is_finite() or value.is_signed() or not 0 <= value <= 1:
        raise ValueError(f"{what} must be from 0 to 1 (0.11 means 11%), got {value}")
    return value


def _larger(a: Money, b: Money) -> Money:
    return a if a.cents >= b.cents else b


def _smaller(a: Money, b: Money) -> Money:
    return a if a.cents <= b.cents else b


@dataclass(frozen=True, slots=True)
class PersonTaxInput:
    user_id: UserId
    gross_annual: Money
    state: str
    retirement_pct: Decimal
    retirement_type: RetirementType

    def __post_init__(self) -> None:
        _check_money(self.gross_annual, "gross_annual")
        _check_fraction(self.retirement_pct, "retirement_pct")
        if type(self.retirement_type) is not RetirementType:
            raise TypeError(
                f"retirement_type must be a RetirementType, got {self.retirement_type!r}"
            )
        if type(self.state) is not str:
            raise TypeError(f"state must be a two-letter code, got {self.state!r}")


@dataclass(frozen=True, slots=True)
class TaxBreakdown:
    """Yearly amounts unless produced by `monthly()`. net = gross - retirement - all taxes.

    Checked when built: every line is non-negative Money except net, and net adds up exactly.
    """

    gross: Money
    retirement: Money
    federal: Money
    state: Money
    social_security: Money
    medicare: Money
    additional_medicare: Money
    net: Money

    def __post_init__(self) -> None:
        for field in fields(self):
            value: Money = getattr(self, field.name)
            if field.name == "net":
                if type(value) is not Money:
                    raise TypeError(f"net must be Money, got {type(value).__name__}")
            else:
                _check_money(value, field.name)
        if self.net != _net(*self._lines()):
            raise ValueError(
                f"net {self.net.to_decimal()} is not gross - retirement - taxes "
                f"({_net(*self._lines()).to_decimal()})"
            )

    def _lines(self) -> tuple[Money, Money, Money, Money, Money, Money, Money]:
        return (
            self.gross,
            self.retirement,
            self.federal,
            self.state,
            self.social_security,
            self.medicare,
            self.additional_medicare,
        )

    def monthly(self) -> TaxBreakdown:
        """Each line divided by 12 (ROUND_HALF_UP); net is worked out from the monthly lines so
        the month still adds up. It can differ from net / 12 by a few cents."""
        gross, retirement, federal, state, ss, medicare, additional = (
            line.monthly() for line in self._lines()
        )
        lines = (gross, retirement, federal, state, ss, medicare, additional)
        return TaxBreakdown(*lines, _net(*lines))


def _net(gross: Money, *deductions: Money) -> Money:
    net = gross
    for amount in deductions:
        net -= amount
    return net


def _total(breakdowns: Sequence[TaxBreakdown]) -> TaxBreakdown:
    sums = [
        sum((getattr(b, field.name) for b in breakdowns), ZERO) for field in fields(TaxBreakdown)
    ]
    return TaxBreakdown(*sums)


@dataclass(frozen=True, slots=True)
class MonthlyTakeHome:
    """One month of a HouseholdTaxResult; `combined` is the sum of the people.

    Its own type, without a `monthly()`, so a month can't be divided by 12 again or passed where
    the yearly result is expected.
    """

    filing_status: FilingStatus
    per_person: Mapping[UserId, TaxBreakdown]
    combined: TaxBreakdown


@dataclass(frozen=True, slots=True)
class HouseholdTaxResult:
    filing_status: FilingStatus
    per_person: Mapping[UserId, TaxBreakdown]
    combined: TaxBreakdown

    def monthly(self) -> MonthlyTakeHome:
        """Each person's `monthly()`, and a household column that is their sum, so the columns
        on screen add up. (`combined.monthly()` can differ from that sum by a cent.)"""
        per_person = {user: b.monthly() for user, b in self.per_person.items()}
        return MonthlyTakeHome(
            self.filing_status, MappingProxyType(per_person), _total(list(per_person.values()))
        )


def progressive_tax(taxable: Money, brackets: Sequence[Bracket]) -> Money:
    """Tax on `taxable` across ascending brackets. Zero if taxable <= 0 or no brackets.

    Each slice's tax is summed exactly and the total rounded once, ROUND_HALF_UP to the cent.
    Raises ValueError if the floors don't strictly climb.
    """
    if type(taxable) is not Money:
        raise TypeError(f"taxable must be Money, got {type(taxable).__name__}")
    rows = tuple(brackets)
    for lower, upper in pairwise(rows):
        if upper.floor.cents <= lower.floor.cents:
            raise ValueError("bracket floors must strictly increase")
    total = Decimal(0)
    for i, row in enumerate(rows):
        if taxable.cents <= row.floor.cents:
            break
        top = taxable if i + 1 == len(rows) else _smaller(taxable, rows[i + 1].floor)
        slice_dollars = (top - row.floor).to_decimal()
        total = _EXACT.add(total, _EXACT.multiply(slice_dollars, row.rate))
    return Money.from_decimal(total)


def retirement_contribution(gross: Money, pct: Decimal, limit: Money) -> Money:
    """gross x pct, capped at the IRS employee deferral limit."""
    _check_money(gross, "gross")
    _check_fraction(pct, "retirement percent")
    _check_money(limit, "retirement limit")
    return _smaller(gross.scale(pct), limit)


def _additional_medicare(wages: Money, rules: FicaRules, status: FilingStatus) -> Money:
    excess = wages - rules.additional_medicare_threshold[status]
    return _larger(excess, ZERO).scale(rules.additional_medicare_rate)


def fica(gross: Money, rules: FicaRules, status: FilingStatus) -> tuple[Money, Money, Money]:
    """(social_security, medicare, additional_medicare) for one person. Never reduced by 401k.

    Additional Medicare here uses `status`'s threshold on this person's wages alone, which is
    right for SINGLE. For MARRIED_JOINT, compute_household_tax applies the joint threshold to the
    couple's combined wages instead (IRS Form 8959) and splits it by wages.
    """
    _check_money(gross, "gross")
    social_security = _smaller(gross, rules.ss_wage_base).scale(rules.ss_rate)
    medicare = gross.scale(rules.medicare_rate)
    return social_security, medicare, _additional_medicare(gross, rules, status)


def _income_tax(wages: Money, deduction: Money, brackets: Sequence[Bracket]) -> Money:
    return progressive_tax(wages - deduction, brackets)


def _state_deduction(rules: StateRules, status: FilingStatus, people: int) -> Money:
    """Standard deduction plus one personal exemption per person on the return."""
    deduction = rules.standard_deduction[status]
    for _ in range(people):
        deduction += rules.personal_exemption
    return deduction


def _check_household(
    people: Sequence[PersonTaxInput], status: FilingStatus, table: TaxYearTable
) -> None:
    if type(status) is not FilingStatus:
        raise TypeError(f"status must be a FilingStatus, got {status!r}")
    if not people:
        raise ValueError("a household with no people has no tax to compute")
    for p in people:
        if type(p) is not PersonTaxInput:
            raise TypeError(f"people must be PersonTaxInput, got {type(p).__name__}")
    ids = [p.user_id for p in people]
    if len(set(ids)) != len(ids):
        raise ValueError(f"each person needs a distinct user_id, got {ids}")
    for p in people:
        if p.state not in table.states:
            raise ValueError(
                f"state {p.state!r} is not in the {table.year} tax table "
                f"(has {sorted(table.states)})"
            )
    if status is FilingStatus.MARRIED_JOINT:
        if len(people) != 2:
            raise ValueError(f"married filing jointly needs exactly two people, got {len(people)}")
        states = {p.state for p in people}
        if len(states) != 1:
            raise ValueError(
                f"married filing jointly needs one state for both people, got {sorted(states)}"
            )


def compute_household_tax(
    people: Sequence[PersonTaxInput],
    status: FilingStatus,
    table: TaxYearTable,
) -> HouseholdTaxResult:
    """Per-person and combined take-home.

    SINGLE: each person taxed separately.
    MARRIED_JOINT: federal and state income tax on combined taxable income with joint brackets,
    split per person by share of taxable income. FICA is always per person, except that the
    additional Medicare threshold applies to the couple's combined wages (split by wages).
    Traditional 401k lowers taxable wages; Roth does not.

    Raises ValueError for MARRIED_JOINT with different states, or a state missing from `table`.
    """
    people = tuple(people)  # read once: a one-shot iterator must not be used up by the checks
    _check_household(people, status, table)
    # A fixed order, so a half-cent tie in a joint split always goes to the same person (the
    # lower user_id) however the caller lists them.
    people = sorted(people, key=lambda p: p.user_id)
    federal_rules = table.federal

    retirement: list[Money] = []
    wages: list[Money] = []  # federal and state taxable wages, before deductions
    for p in people:
        contribution = retirement_contribution(
            p.gross_annual, p.retirement_pct, table.retirement_deferral_limit
        )
        retirement.append(contribution)
        pre_tax = contribution if p.retirement_type is RetirementType.TRADITIONAL else ZERO
        wages.append(p.gross_annual - pre_tax)

    fica_lines = [fica(p.gross_annual, table.fica, status) for p in people]

    if status is FilingStatus.SINGLE:
        federal = [
            _income_tax(w, federal_rules.standard_deduction[status], federal_rules.brackets[status])
            for w in wages
        ]
        state = [
            _income_tax(
                w,
                _state_deduction(table.states[p.state], status, 1),
                table.states[p.state].brackets[status],
            )
            for p, w in zip(people, wages, strict=True)
        ]
        additional = [extra for _, _, extra in fica_lines]
    else:
        joint_wages = sum(wages, ZERO)
        joint_federal = _income_tax(
            joint_wages, federal_rules.standard_deduction[status], federal_rules.brackets[status]
        )
        state_rules = table.states[people[0].state]
        joint_state = _income_tax(
            joint_wages,
            _state_deduction(state_rules, status, len(people)),
            state_rules.brackets[status],
        )
        federal = list(joint_federal.allocate(wages))
        state = list(joint_state.allocate(wages))
        gross = [p.gross_annual for p in people]
        joint_additional = _additional_medicare(sum(gross, ZERO), table.fica, status)
        additional = list(joint_additional.allocate(gross))

    per_person: dict[UserId, TaxBreakdown] = {}
    for i, p in enumerate(people):
        social_security, medicare, _ = fica_lines[i]
        lines = (
            p.gross_annual,
            retirement[i],
            federal[i],
            state[i],
            social_security,
            medicare,
            additional[i],
        )
        per_person[p.user_id] = TaxBreakdown(*lines, _net(*lines))

    return HouseholdTaxResult(
        filing_status=status,
        per_person=MappingProxyType(per_person),
        combined=_total(list(per_person.values())),
    )
