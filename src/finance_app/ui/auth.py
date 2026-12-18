"""Session helpers: who is logged in, and the login guard for pages."""

from __future__ import annotations

from finance_app.domain.models import HouseholdId, User, UserId


def current_user_id() -> UserId | None:
    """The logged-in user's id from NiceGUI user storage, or None."""
    raise NotImplementedError("T06")


def current_household_id() -> HouseholdId | None:
    raise NotImplementedError("T06")


def log_in(user: User) -> None:
    raise NotImplementedError("T06")


def log_out() -> None:
    raise NotImplementedError("T06")


def require_login() -> bool:
    """Redirect to /login and return False when nobody is logged in."""
    raise NotImplementedError("T06")
