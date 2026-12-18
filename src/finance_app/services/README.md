# services

Use cases the UI calls: auth, income, budgeting, linking, sync.

- Import `domain` only. Dependencies (repositories, gateways) come in as keyword arguments typed as domain ports.
- Plain synchronous functions; the UI runs them with `nicegui.run.io_bound`.
- Every call that touches data takes a `household_id` and stays inside that household.
- `container.AppServices` is the bundle `main.py` builds; it holds ports, not concrete adapters.
- Tests in `tests/unit/services/` use small in-memory fakes of the ports.
