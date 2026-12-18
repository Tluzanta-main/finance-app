# ADR-0005: Plaid sandbox first, all ingestion behind `TransactionSource`

- Status: accepted (2026-12-18)

## Context
Most cards can sync through Plaid; some banks can't, so CSV/OFX import is needed later. Plaid production access requires approval.

## Decision
Build against Plaid **sandbox** first. Every ingestion path implements the `TransactionSource` port (`fetch(account, cursor) -> SyncBatch`), and transactions are deduplicated on `external_id`. CSV and OFX come later as further sources.

## Consequences
- Adding CSV/OFX doesn't touch services or UI.
- `Settings.plaid_env` is pinned to `sandbox`; switching to production needs a new ADR.
- Webhooks need a public URL, so syncing starts as a manual "Sync now" action.
