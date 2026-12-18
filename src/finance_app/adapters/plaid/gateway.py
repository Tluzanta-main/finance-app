"""Plaid Link: link tokens and public-token exchange."""

from __future__ import annotations

from finance_app.domain.models import UserId
from finance_app.domain.ports import LinkedAccount


class PlaidGateway:
    """Implements domain.ports.BankLinkGateway."""

    def __init__(self, client_id: str, secret: str, environment: str) -> None:
        raise NotImplementedError("T08")

    def create_link_token(self, user_id: UserId) -> str:
        raise NotImplementedError("T08")

    def exchange_public_token(self, public_token: str) -> tuple[str, list[LinkedAccount]]:
        raise NotImplementedError("T08")
