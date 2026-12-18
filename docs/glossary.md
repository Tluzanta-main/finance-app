# Glossary

Use these words the same way in code, the database, and chat.

| Term | Meaning | In code |
|---|---|---|
| Household | The shared space for both partners. All data belongs to one household. | `Household` |
| User / partner | One person who logs in. | `User` |
| Account | A credit card or bank account linked through Plaid or imported. | `Account` |
| Source | Where transactions come from: Plaid, CSV, or OFX. | `SourceKind`, `TransactionSource` |
| Transaction | One posted charge or credit. Positive amount = money spent. | `Transaction` |
| External ID | The source's own ID for a transaction; used to avoid duplicates. | `external_id` |
| Cursor | Plaid's bookmark for "changes since the last sync". | `get_cursor` / `set_cursor` |
| Category | A spending bucket: Rent, Utilities, Car, Subscriptions (fixed); Groceries, Miscellaneous (variable). | `Category`, `CategoryKind` |
| Budget | The planned amount for one category in one month. | `Budget` |
| Budget vs actual | Planned vs spent per category for a month. | `CategoryActual` |
| Gross | Yearly salary before anything is taken out. | `gross_annual` |
| 401k contribution | Salary × contribution % (capped at the IRS limit). | `retirement_contribution` |
| Roth / traditional | Roth: after-tax, no effect on income tax. Traditional: pre-tax, lowers taxable wages. | `RetirementType` |
| FICA | Social Security + Medicare (+ additional Medicare above a threshold). Never reduced by 401k. | `fica()` |
| Filing status | The switch between single and married filing jointly. | `FilingStatus` |
| Take-home / net | Gross − 401k − federal − state − FICA. | `TaxBreakdown.net` |
| Leftover | Monthly take-home minus monthly planned budgets; yearly = × 12. | `LeftoverProjection` |
| Tax table | One year's federal, FICA, 401k-limit and state rules, with sources. | `TaxYearTable`, `tax_tables/<year>.toml` |
