# ADR-0003: Money as integer cents

- Status: accepted (2026-12-18)

## Context
Floating point can't represent most cent values exactly, so totals drift.

## Decision
All amounts use the `Money` value type holding integer cents. Rates are `Decimal`. Conversions and percentage math round ROUND_HALF_UP to the cent.

## Consequences
- Totals always reconcile to the cent.
- Plaid returns floats: adapters convert them via `Decimal(str(value))` before building `Money`.
- `scripts/money_lint.py` (run by `scripts/check.py`, ADR-0007) enforces this. In `domain` and `services` it rejects float literals and the `float` type, `round()` (also uncalled, or as `<module>.round`), `int()` on non-literals, `math.floor/ceil/trunc`, `/`, `//`, `%` or `divmod` on `.cents` (use `Money.scale` / `monthly` / `allocate`), `quantize`/`to_integral*` without `ROUND_HALF_UP`, and changing the context's rounding. Everywhere in `src/` it rejects `tomllib` loads without `parse_float=Decimal`. It is a pattern check, not type inference: `Money`'s own type guards and pyright strict cover the rest.
