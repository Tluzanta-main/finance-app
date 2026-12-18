# ADR-0006: Local accounts, argon2, home network + private VPN

- Status: accepted (2026-12-18)

## Context
Each partner uses their own device. The data is sensitive. Remote access must cost nothing.

## Decision
- Two local user accounts; passwords hashed with argon2; sessions in NiceGUI user storage signed with `APP_SECRET_KEY`.
- Every query is scoped to the logged-in household.
- The app listens on the home network only. Away from home: Tailscale's free Personal plan; if that ever stops being free, use WireGuard or self-hosted Headscale (open source, no subscription). Never expose a public port.

## Consequences
- No hosting cost; the app doesn't depend on which VPN is used.
- Auth is hand-built, so it is a strict-review ticket (T06).
- Plaid access tokens are encrypted at rest with Fernet (`TOKEN_ENCRYPTION_KEY`).
