# ui

NiceGUI pages: login, dashboard, transactions, budget, income, accounts. One module per page under `pages/`, each with `register(services)`.

- Import `services` (and domain types for display), never `adapters` or `main`.
- Every page except `/login` starts with `require_login()` and uses the logged-in household only.
- No business math here: totals, taxes and projections come from services.
- Run blocking service calls with `nicegui.run.io_bound`.
- Verify pages by running the app and taking a screenshot; numbers must match the service tests.
