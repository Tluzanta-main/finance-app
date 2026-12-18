"""Link a bank through Plaid Link (sandbox first)."""

from __future__ import annotations

from finance_app.domain.models import Account, HouseholdId, UserId
from finance_app.domain.ports import AccountRepository, BankLinkGateway, TokenCipher


def start_link(user_id: UserId, *, bank_link: BankLinkGateway) -> str:
    """A link token for the Plaid Link widget."""
    raise NotImplementedError("T08")


def complete_link(
    household_id: HouseholdId,
    user_id: UserId,
    public_token: str,
    *,
    bank_link: BankLinkGateway,
    cipher: TokenCipher,
    accounts: AccountRepository,
) -> list[Account]:
    """Exchange the public token, store the access token encrypted, save the accounts."""
    raise NotImplementedError("T08")
