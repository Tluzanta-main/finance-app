# domain

Pure business rules and types: `Money`, entities, budget math, the leftover projection, the tax engine, and the ports (Protocols) that adapters implement.

- Standard library only: no `finance_app.*` layers, no third-party packages (enforced by `lint-imports`).
- No I/O: no files, network, database, clock, or environment.
- Amounts are `Money`; rates are `Decimal`.
- Tax rule values never appear here. `tax/tables.py` defines their shape; `tax_tables/*.toml` holds the numbers.
- Every function here gets unit tests in `tests/unit/domain/`.
