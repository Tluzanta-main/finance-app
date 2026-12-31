"""T05: repository methods take a household (ADR-0006). The exceptions are listed here.

A failure means a new method doesn't say which household it is for: give it a `household_id`.
"""

import inspect
import typing

from finance_app.domain import ports
from finance_app.domain.models import Account, Budget, Household, HouseholdId

# These carry the household inside them.
SCOPED = {HouseholdId, Household, Budget, Account}

# Methods that take only an id. The caller must have got it from its own household.
BY_ID_ONLY = {
    "AccountRepository.access_token",
    "AccountRepository.get",
    "IncomeProfileRepository.save",
    "TransactionRepository.get_cursor",
    "TransactionRepository.remove_by_external_ids",
    "TransactionRepository.set_category",
    "TransactionRepository.set_cursor",
    "UserRepository.by_username",  # login: the household isn't known yet
    "UserRepository.get",
}


def _parameter_types(function: object) -> set[object]:
    hints = typing.get_type_hints(function)
    hints.pop("return", None)
    return set(hints.values())


def test_every_repository_method_names_its_household_or_is_listed() -> None:
    unscoped = {
        f"{name}.{method}"
        for name, port in vars(ports).items()
        if name.endswith("Repository")
        for method, function in inspect.getmembers(port, inspect.isfunction)
        if not method.startswith("_") and not SCOPED & _parameter_types(function)
    }
    assert unscoped == BY_ID_ONLY
