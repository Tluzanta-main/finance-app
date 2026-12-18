# ADR-0007: Corrections become deterministic checks, not prose

- Status: accepted (2026-12-18)
- Source: "All Code Is Slop (Except Mine)", Lauren Tan

## Context
Agents copy what is already in the codebase, and they treat prose rules (agent instructions, ADR sentences, comments) as optional or as a place to justify workarounds. A review finding written down only as a note will come back in a later ticket.

## Decision
Invest in this order (the "inverted pyramid"):
1. **Architecture and APIs** that make the right thing the easy thing (e.g. `Money` is the only way to do money math).
2. **Static checks** with error messages that say how to fix the problem: pyright strict, ruff, `lint-imports`, `scripts/money_lint.py`.
3. **Verification**: example tests plus property-based tests (Hypothesis) against an independent oracle.
4. **Prose** (agent instructions, READMEs, ADRs) only for judgment calls that can't be checked.

Every review finding or correction gets turned into a test, lint rule, check, or API change: first a failing test (red), then the fix. If one really can't be checked, say why.

## Consequences
- `scripts/check.py` grows with the project; each new rule gets its own tests and a planted-violation run.
- `spec-reviewer` findings name the check that would have caught them.
- More time goes into checks than into code, on purpose.
- First use (T01): the reviewer's three minor findings became tests; ADR-0003's "no float" sentence became `scripts/money_lint.py`.
