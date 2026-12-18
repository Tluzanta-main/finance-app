"""Register and log in household members."""

from __future__ import annotations

from finance_app.domain.models import HouseholdId, User
from finance_app.domain.ports import PasswordHasher, UserRepository


def register_user(
    username: str,
    password: str,
    display_name: str,
    household_id: HouseholdId,
    *,
    users: UserRepository,
    hasher: PasswordHasher,
) -> User:
    """Create a user. Raises ValueError if the username is taken or the password is too short."""
    raise NotImplementedError("T06")


def authenticate(
    username: str, password: str, *, users: UserRepository, hasher: PasswordHasher
) -> User | None:
    """The user if the password matches, else None (same result for unknown usernames)."""
    raise NotImplementedError("T06")
