# ADR-0004: Tax rules as versioned data, engine as pure code

- Status: accepted (2026-12-18)

## Context
Brackets, deductions, the Social Security wage base and the 401k limit change every year. Oklahoma is needed now; other states may come later.

## Decision
One TOML file per tax year (`tax_tables/<year>.toml`) holds federal, FICA, 401k-limit and per-state rules, each with an official source URL. The engine (`domain/tax/engine.py`) is pure and contains no numbers.

## Consequences
- A new year or new state is a data change plus tests, not a code change.
- A human checks every new table against IRS / SSA / Oklahoma Tax Commission sources before merge.
- Results are estimates: standard deduction, wages only, no credits or local taxes.
