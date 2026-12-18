"""Money as integer cents. Never use float for amounts (ADR-0003)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class Money:
    """An amount in US cents. Positive or negative."""

    cents: int

    @classmethod
    def from_decimal(cls, amount: Decimal) -> Money:
        """Convert dollars to Money, rounding ROUND_HALF_UP to the cent."""
        raise NotImplementedError("T01")

    def to_decimal(self) -> Decimal:
        """Dollars as an exact Decimal with two places."""
        raise NotImplementedError("T01")

    def __add__(self, other: Money) -> Money:
        raise NotImplementedError("T01")

    def __sub__(self, other: Money) -> Money:
        raise NotImplementedError("T01")

    def __neg__(self) -> Money:
        raise NotImplementedError("T01")

    def scale(self, rate: Decimal) -> Money:
        """Multiply by a rate (e.g. 0.11 for 11%), rounding ROUND_HALF_UP to the cent."""
        raise NotImplementedError("T01")

    def monthly(self) -> Money:
        """One twelfth of a yearly amount, rounding ROUND_HALF_UP to the cent."""
        raise NotImplementedError("T01")


ZERO = Money(0)
