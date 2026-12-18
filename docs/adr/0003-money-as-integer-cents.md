# ADR-0003: Money as integer cents

- Status: accepted (2026-12-18)

## Context
Floating point can't represent most cent values exactly, so totals drift.

## Decision
All amounts use the `Money` value type holding integer cents. Rates are `Decimal`. Conversions and percentage math round ROUND_HALF_UP to the cent.

## Consequences
- Totals always reconcile to the cent.
- Plaid returns floats: adapters convert them via `Decimal(str(value))` before building `Money`.
- `float`, builtin `round()`, and `quantize()` without `ROUND_HALF_UP` are rejected in `domain` and `services` by `scripts/money_lint.py`, part of `scripts/check.py` (ADR-0007).
