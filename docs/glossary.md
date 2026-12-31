# Glossary

Use these words the same way in code, the database, and chat.

| Term | Meaning | In code |
|---|---|---|
| Money | An amount in whole US cents. Every calculation rounds half a cent away from zero (ROUND_HALF_UP). | `Money`, `ZERO` |
| Household | The shared space for both partners. All data belongs to one household. | `Household` |
| User / partner | One person who logs in. | `User` |
| Account | A credit card or bank account linked through Plaid or imported. | `Account` |
| Source | Where transactions come from: Plaid, CSV, or OFX. | `SourceKind`, `TransactionSource` |
| Incoming transaction / sync batch | What a source returns before it is stored: transactions added, changed and removed since the cursor. | `IncomingTransaction`, `SyncBatch` |
| Linked account | An account the bank reports after a Plaid link, before we store it. | `LinkedAccount` |
| Transaction | One posted charge or credit. Positive amount = money spent. | `Transaction` |
| External ID | The source's own ID for a transaction; used to avoid duplicates. | `external_id` |
| Cursor | Plaid's bookmark for "changes since the last sync". | `get_cursor` / `set_cursor` |
| Category | A spending bucket: Rent, Utilities, Car, Subscriptions (fixed); Groceries, Miscellaneous (variable). | `Category`, `CategoryKind` |
| Chosen category | A category a person picked for a transaction. A sync never changes it. | `set_category`, `category_is_manual` |
| Budget | The planned amount for one category in one month (a budget period). Never negative. | `Budget`, `YearMonth` |
| Budget vs actual | Planned vs spent per budgeted category for a month. Refunds lower spent; the person filter changes spent, not planned. | `CategoryActual` |
| Income profile | One person's salary, state, and 401k settings for a tax year. | `IncomeProfile`, `PersonTaxInput` (what the tax engine reads) |
| Gross | Yearly salary before anything is taken out. | `gross_annual` |
| 401k contribution | Salary × contribution % (capped at the IRS limit). | `retirement_contribution` |
| Roth / traditional | Roth: after-tax, no effect on income tax. Traditional: pre-tax, lowers taxable wages. | `RetirementType` |
| FICA | Social Security + Medicare (+ additional Medicare above a threshold). Never reduced by 401k. | `fica()` |
| Filing status | The switch between single and married filing jointly. | `FilingStatus` |
| Take-home / net | Gross − 401k − federal − state − FICA. | `TaxBreakdown.net` |
| Household take-home | Everyone's tax breakdown and their sum: a year, or one month (the sum of each person's month). | `HouseholdTaxResult`, `MonthlyTakeHome` |
| Leftover | Monthly take-home minus monthly planned budgets; yearly = × 12. | `LeftoverProjection` |
| Tax table | One year's federal, FICA, 401k-limit and state rules, with sources. | `TaxYearTable`, `tax_tables/<year>.toml` |
| Tax rules | The parts of a tax table. A bracket is a rate and the income it starts at. | `Bracket`, `FederalRules`, `FicaRules`, `StateRules` |
| Port | An interface the domain defines and an adapter implements. | `BankLinkGateway`, `TokenCipher`, `PasswordHasher`, `TaxTableProvider` |
| Repository | A port that loads and saves one kind of data, always for one household. | `HouseholdRepository`, `UserRepository`, `IncomeProfileRepository`, `AccountRepository`, `CategoryRepository`, `BudgetRepository`, `TransactionRepository` |
