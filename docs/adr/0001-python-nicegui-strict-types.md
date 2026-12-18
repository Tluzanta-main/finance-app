# ADR-0001: Python + NiceGUI with pyright strict

- Status: accepted (2026-12-18)

## Context
Two partners use the app from their own devices. The owner prefers Python. Agents need fast, deterministic feedback when they break a contract.

## Decision
Python 3.12+, NiceGUI for the web UI, `pyright` in strict mode, `ruff` for lint/format, `pytest`, managed with `uv`.

## Consequences
- One language for UI and logic; NiceGUI serves to phones and laptops on the home network.
- Strict typing gives agents immediate errors; untyped third-party code (e.g. Plaid SDK) is wrapped inside adapters.
- NiceGUI has no built-in auth, so we build login ourselves (see ADR-0006).
