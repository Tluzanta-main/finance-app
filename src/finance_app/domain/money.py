"""Money as integer cents. Never use float for amounts (ADR-0003).

All rounding is ROUND_HALF_UP to the cent: ties go away from zero, so 0.005 -> 0.01 and
-0.005 -> -0.01. The math is done on exact integers (via `Decimal.as_integer_ratio`), so results
never depend on the caller's `decimal` context precision or rounding mode.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

_CENTS_PER_DOLLAR = 100
_MONTHS_PER_YEAR = 12
_MAX_ABS_EXPONENT = 100


def _div_round_half_up(numerator: int, denominator: int) -> int:
    """numerator / denominator rounded to the nearest int, ties away from zero (denominator > 0)."""
    quotient, remainder = divmod(abs(numerator), denominator)
    if 2 * remainder >= denominator:
        quotient += 1
    return -quotient if numerator < 0 else quotient


def _exact_ratio(value: Decimal, what: str) -> tuple[int, int]:
    """value as (numerator, positive denominator).

    TypeError unless value is a Decimal (no float, ADR-0003). ValueError for NaN, infinity, or an
    exponent beyond +/-_MAX_ABS_EXPONENT, which would otherwise build a huge integer and hang.
    """
    if type(value) is not Decimal:
        raise TypeError(f"{what} must be a Decimal, got {type(value).__name__}")
    if not value.is_finite():
        raise ValueError(f"{what} must be a finite Decimal, got {value}")
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and abs(exponent) > _MAX_ABS_EXPONENT:
        raise ValueError(f"{what} exponent {exponent} is outside +/-{_MAX_ABS_EXPONENT}")
    return value.as_integer_ratio()


@dataclass(frozen=True, slots=True)
class Money:
    """An amount in US cents. Positive or negative."""

    cents: int

    def __post_init__(self) -> None:
        # Keeps float (and Decimal, bool) out of cents. Exact type on purpose: bool is an int.
        if type(self.cents) is not int:
            raise TypeError(f"Money.cents must be int, got {type(self.cents).__name__}")

    @classmethod
    def from_decimal(cls, amount: Decimal) -> Money:
        """Convert dollars to Money, rounding ROUND_HALF_UP to the cent."""
        numerator, denominator = _exact_ratio(amount, "amount")
        return cls(_div_round_half_up(numerator * _CENTS_PER_DOLLAR, denominator))

    def to_decimal(self) -> Decimal:
        """Dollars as an exact Decimal with two places."""
        sign = 1 if self.cents < 0 else 0
        digits = Decimal(abs(self.cents)).as_tuple().digits  # Decimal(int) is always exact
        return Decimal((sign, digits, -2))

    def __add__(self, other: Money) -> Money:
        if type(other) is not Money:
            return NotImplemented
        return Money(self.cents + other.cents)

    def __sub__(self, other: Money) -> Money:
        if type(other) is not Money:
            return NotImplemented
        return Money(self.cents - other.cents)

    def __neg__(self) -> Money:
        return Money(-self.cents)

    def scale(self, rate: Decimal) -> Money:
        """Multiply by a rate (e.g. 0.11 for 11%), rounding ROUND_HALF_UP to the cent."""
        numerator, denominator = _exact_ratio(rate, "rate")
        return Money(_div_round_half_up(self.cents * numerator, denominator))

    def monthly(self) -> Money:
        """One twelfth of a yearly amount, rounding ROUND_HALF_UP to the cent."""
        return Money(_div_round_half_up(self.cents, _MONTHS_PER_YEAR))

    def allocate(self, weights: Sequence[Money]) -> tuple[Money, ...]:
        """Split this amount in proportion to `weights`; the parts always sum to it exactly.

        Cumulative rounding: part k = round(amount x (w1 + ... + wk) / total) minus the parts
        before it, each rounded ROUND_HALF_UP. Every part is within one cent of its exact share,
        and a zero weight gets nothing. With two weights the first part is exactly its share
        rounded half up. Weights must be non-negative Money; they may all be zero only when the
        amount is zero.
        """
        for weight in weights:
            if type(weight) is not Money:
                raise TypeError(f"weights must be Money, got {type(weight).__name__}")
        if not weights:
            raise ValueError("allocate needs at least one weight")
        if any(weight.cents < 0 for weight in weights):
            raise ValueError("allocate weights must not be negative")
        total = sum(weight.cents for weight in weights)
        if total == 0:
            if self.cents != 0:
                raise ValueError("cannot split a non-zero amount when every weight is zero")
            return tuple(Money(0) for _ in weights)
        parts: list[Money] = []
        running = 0
        allocated = 0
        for weight in weights:
            running += weight.cents
            upto = _div_round_half_up(self.cents * running, total)
            parts.append(Money(upto - allocated))
            allocated = upto
        return tuple(parts)


ZERO = Money(0)
