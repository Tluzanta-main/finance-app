# Finance App

A budgeting app for a two-person household. It answers one question: **after taxes, 401k and planned bills, what's left each month?**

> **Status: in progress.** The calculations and the database are built and tested. The login, Plaid connection and screens are not built yet, so there is no app to open. See [Status](#status).

## Example

A made-up household in Oklahoma: salaries of $85,000 (11% to a Roth 401k) and $62,000 (6% to a Roth 401k), with $3,460 a month in planned spending. 2026 tax rules, per month:

| | Filing single | Married filing jointly |
|---|---:|---:|
| Gross pay | $12,250.00 | $12,250.00 |
| Roth 401k | −$1,089.17 | −$1,089.17 |
| Federal income tax | −$1,260.83 | −$1,223.33 |
| Oklahoma income tax | −$460.33 | −$460.33 |
| Social Security | −$759.50 | −$759.50 |
| Medicare | −$177.63 | −$177.63 |
| **Take-home pay** | **$8,502.54** | **$8,540.04** |
| Planned spending | −$3,460.00 | −$3,460.00 |
| **Left over** | **$5,042.54** | **$5,080.04** |

These figures come from the tests: [take-home pay](tests/integration/test_take_home_2026.py) and [leftover](tests/integration/test_leftover_2026.py).

Results are estimates. They assume wages only and the standard deduction, with no credits or local taxes.

## Status

| Part | State |
|---|---|
| Exact money math | Done |
| 2026 tax rules: federal, Social Security, Medicare, Oklahoma, 401k limit | Done |
| Take-home pay, single or married filing jointly, Roth or traditional 401k | Done |
| Budget vs. actual spending, and the leftover projection | Done |
| Database and default categories | Done |
| Login for two people | Next |
| Screens: income, budget, transactions, dashboard | Planned |
| Bank and card transactions through Plaid (test data first) | Planned |
| CSV and OFX import | Planned |

Functions that aren't built yet have their signatures in place and raise `NotImplementedError`.

## Try it

You need [uv](https://docs.astral.sh/uv/). No accounts or keys are required.

```
git clone https://github.com/Tluzanta-main/finance-app.git
cd finance-app
uv sync
uv run python scripts/check.py
```

The last command runs every check, including the tests. To calculate take-home pay yourself, save this as `example.py` in the project folder and run `uv run python example.py`:

```python
from decimal import Decimal
from pathlib import Path

from finance_app.adapters.tax_tables import TomlTaxTableProvider
from finance_app.domain.models import FilingStatus, RetirementType, UserId
from finance_app.domain.money import Money
from finance_app.domain.tax.engine import PersonTaxInput, compute_household_tax

table = TomlTaxTableProvider(Path("tax_tables")).for_year(2026)
person = PersonTaxInput(
    user_id=UserId(1),
    gross_annual=Money.from_decimal(Decimal("85000")),
    state="OK",
    retirement_pct=Decimal("0.11"),
    retirement_type=RetirementType.ROTH,
)
result = compute_household_tax([person], FilingStatus.SINGLE, table)
print(result.combined.net.to_decimal())  # yearly take-home: 55998.00
```

## How it's designed

```mermaid
flowchart LR
  UI[ui: screens] --> SVC[services: use cases]
  SVC --> DOM[domain: money, tax and budget rules]
  ADP[adapters: database, Plaid, tax files] --> DOM
```

The `domain` layer holds the rules and uses only Python's standard library, so it can be tested without a database, a network or a screen. An automated check fails if a layer imports something it shouldn't.

- **Money is whole cents, never floating point.** Floats can't represent most cent values, so totals drift. A custom lint rejects them in the money code. ([ADR-0003](docs/adr/0003-money-as-integer-cents.md))
- **Tax rules are data, not code.** Each year is one file, [`tax_tables/2026.toml`](tax_tables/2026.toml), and every section must cite an official `.gov` source or it won't load. ([ADR-0004](docs/adr/0004-tax-rules-as-data.md))
- **Every transaction source uses the same interface.** Plaid comes first, and CSV and OFX can be added without changing the rest of the app. ([ADR-0005](docs/adr/0005-plaid-sandbox-first-transaction-source.md))
- **Private by design.** The plan is hashed passwords, encrypted bank tokens, and access only over the home network or a VPN. No keys or financial data belong in this repo. ([ADR-0006](docs/adr/0006-auth-and-network-access.md))

All the decisions are in [`docs/adr/`](docs/adr/), and the terms are in the [glossary](docs/glossary.md).

Built with Python 3.12, SQLite and SQLAlchemy, with NiceGUI and Plaid chosen for the parts still to come.

## How it's tested

`scripts/check.py` runs formatting, linting, strict type checking, the layer check, the money lint and the tests (491 when the leftover projection was finished).

- **Published amounts:** where the IRS or Oklahoma prints a worked-out tax amount, a test recalculates it from the tax file. That catches a mistyped rate or bracket.
- **Hand-worked examples:** the take-home and leftover figures were worked out step by step, separately from the code.
- **Property tests:** [Hypothesis](https://hypothesis.readthedocs.io/) tries many random inputs against rules that must always hold, such as "the household total equals the sum of its people".
- **Planted bugs:** the code is broken on purpose to see whether a test notices. In the budget work, 7 planted bugs got past the tests during review. Each one is now caught by a test.

## How it's built

I set the requirements, make the design decisions, check the tax numbers against the official sources and approve each merge. Claude Code writes the code and tests from that plan, one small ticket at a time. A separate AI reviewer checks the riskier tickets, such as money and tax, and every problem it finds becomes an automated check where possible ([ADR-0007](docs/adr/0007-corrections-become-deterministic-checks.md)).

The reviewer's instructions are in [`.claude/agents/spec-reviewer.md`](.claude/agents/spec-reviewer.md).
