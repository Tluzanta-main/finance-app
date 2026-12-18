"""Plaid /transactions/sync as a TransactionSource."""

from __future__ import annotations

from finance_app.domain.models import Account, SourceKind
from finance_app.domain.ports import AccountRepository, SyncBatch, TokenCipher


class PlaidTransactionSource:
    """Implements domain.ports.TransactionSource."""

    def __init__(
        self,
        client_id: str,
        secret: str,
        environment: str,
        *,
        accounts: AccountRepository,
        cipher: TokenCipher,
    ) -> None:
        raise NotImplementedError("T09")

    @property
    def kind(self) -> SourceKind:
        return SourceKind.PLAID

    def fetch(self, account: Account, cursor: str | None) -> SyncBatch:
        """Pages through /transactions/sync until has_more is false."""
        raise NotImplementedError("T09")
