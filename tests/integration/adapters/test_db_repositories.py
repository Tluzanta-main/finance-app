"""T05: the repositories, on a temporary SQLite file built by the migration.

Two households live in every test database, so a query that forgets its household fails here.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from threading import Barrier

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from finance_app.adapters.db.engine import make_engine, make_session_factory
from finance_app.adapters.db.repositories import (
    SqlAccountRepository,
    SqlBudgetRepository,
    SqlCategoryRepository,
    SqlHouseholdRepository,
    SqlIncomeProfileRepository,
    SqlTransactionRepository,
    SqlUserRepository,
)
from finance_app.domain.models import (
    DEFAULT_CATEGORIES,
    Account,
    AccountId,
    Budget,
    CategoryId,
    FilingStatus,
    Household,
    HouseholdId,
    IncomeProfile,
    RetirementType,
    SourceKind,
    TransactionId,
    User,
    UserId,
    YearMonth,
)
from finance_app.domain.money import Money
from finance_app.domain.ports import (
    AccountRepository,
    BudgetRepository,
    CategoryRepository,
    HouseholdRepository,
    IncomeProfileRepository,
    IncomingTransaction,
    LinkedAccount,
    TransactionRepository,
    UserRepository,
)

OURS, THEIRS, NOWHERE = HouseholdId(1), HouseholdId(2), HouseholdId(99)
MARCH = YearMonth(2026, 3)


@dataclass(frozen=True)
class Repositories:
    """Typed as the domain's ports, so pyright checks that each class implements its port."""

    households: HouseholdRepository
    users: UserRepository
    profiles: IncomeProfileRepository
    accounts: AccountRepository
    categories: CategoryRepository
    budgets: BudgetRepository
    transactions: TransactionRepository


def _repositories(sessions: sessionmaker[Session]) -> Repositories:
    return Repositories(
        households=SqlHouseholdRepository(sessions),
        users=SqlUserRepository(sessions),
        profiles=SqlIncomeProfileRepository(sessions),
        accounts=SqlAccountRepository(sessions),
        categories=SqlCategoryRepository(sessions),
        budgets=SqlBudgetRepository(sessions),
        transactions=SqlTransactionRepository(sessions),
    )


@pytest.fixture
def db(sessions: sessionmaker[Session]) -> Repositories:
    db = _repositories(sessions)
    db.households.save(Household(OURS, "Ours", FilingStatus.SINGLE))
    db.households.save(Household(THEIRS, "Theirs", FilingStatus.MARRIED_JOINT))
    return db


def _user(db: Repositories, name: str = "alex", household: HouseholdId = OURS) -> User:
    return db.users.add(household, name, name.title(), f"hash of {name}")


def _account(db: Repositories, owner: User, ref: str = "ref-1") -> Account:
    linked = [LinkedAccount(ref, f"Card {ref}")]
    return db.accounts.add_linked(
        owner.household_id, owner.id, SourceKind.PLAID, linked, b"encrypted"
    )[0]


def _category(db: Repositories, name: str, household: HouseholdId = OURS) -> CategoryId:
    category = db.categories.by_name(household, name)
    assert category is not None
    return category.id


def _incoming(
    external_id: str = "t1", cents: int = 1234, posted: date = date(2026, 3, 15)
) -> IncomingTransaction:
    return IncomingTransaction(external_id, posted, Money(cents), "Shop", "SHOP 42", "FOOD")


# --- Households and default categories ---------------------------------------------


def test_a_household_round_trips_and_its_filing_status_can_switch(db: Repositories) -> None:
    assert db.households.get(OURS) == Household(OURS, "Ours", FilingStatus.SINGLE)
    switched = Household(OURS, "Home", FilingStatus.MARRIED_JOINT)
    db.households.save(switched)
    assert db.households.get(OURS) == switched
    assert db.households.get(THEIRS).name == "Theirs"


def test_a_new_household_starts_with_the_default_categories_in_order(db: Repositories) -> None:
    for household in (OURS, THEIRS):
        found = db.categories.in_household(household)
        assert tuple((c.name, c.kind) for c in found) == DEFAULT_CATEGORIES
        assert {c.household_id for c in found} == {household}


def test_saving_a_household_again_does_not_seed_it_again(
    db: Repositories, sessions: sessionmaker[Session]
) -> None:
    with sessions.begin() as session:  # as if the household had removed one
        session.execute(text("DELETE FROM categories WHERE household_id = 1 AND name = 'Car'"))
    db.households.save(Household(OURS, "Ours", FilingStatus.MARRIED_JOINT))
    names = [c.name for c in db.categories.in_household(OURS)]
    assert names == ["Rent", "Utilities", "Subscriptions", "Groceries", "Miscellaneous"]


def test_a_category_is_found_by_name_within_its_household_only(db: Repositories) -> None:
    ours, theirs = (db.categories.by_name(h, "Rent") for h in (OURS, THEIRS))
    assert ours is not None and theirs is not None
    assert (ours.household_id, theirs.household_id) == (OURS, THEIRS)
    assert ours.id != theirs.id
    assert db.categories.by_name(OURS, "Yachts") is None
    assert db.categories.by_name(NOWHERE, "Rent") is None


# --- Users --------------------------------------------------------------------------


def test_a_user_is_found_by_id_and_by_username_with_the_hash(db: Repositories) -> None:
    added = _user(db, "alex")
    assert added == User(added.id, OURS, "alex", "Alex")
    assert db.users.get(added.id) == added
    assert db.users.by_username("alex") == (added, "hash of alex")
    assert db.users.by_username("nobody") is None


def test_in_household_lists_only_that_household(db: Repositories) -> None:
    alex, sam, other = _user(db, "alex"), _user(db, "sam"), _user(db, "kim", THEIRS)
    assert db.users.in_household(OURS) == [alex, sam]
    assert db.users.in_household(THEIRS) == [other]
    assert db.users.in_household(NOWHERE) == []


@pytest.mark.parametrize("household", [OURS, THEIRS])
def test_a_username_can_be_taken_once_across_all_households(
    db: Repositories, household: HouseholdId
) -> None:
    alex = _user(db, "alex")
    with pytest.raises(ValueError, match="'alex' is already taken"):
        db.users.add(household, "alex", "Someone else", "another hash")
    assert db.users.by_username("alex") == (alex, "hash of alex")


# --- Income profiles ----------------------------------------------------------------


def _profile(user: User, cents: int = 8_500_000, year: int = 2026) -> IncomeProfile:
    return IncomeProfile(user.id, year, Money(cents), "OK", Decimal("0.11"), RetirementType.ROTH)


def test_profiles_are_listed_per_household_and_year(db: Repositories) -> None:
    alex, sam, other = _user(db, "alex"), _user(db, "sam"), _user(db, "kim", THEIRS)
    for profile in (_profile(alex), _profile(sam, 6_200_000), _profile(other), _profile(alex, 1)):
        db.profiles.save(profile)  # the last one replaces the first
    db.profiles.save(_profile(alex, 2, year=2025))
    assert db.profiles.for_household(OURS, 2026) == [_profile(alex, 1), _profile(sam, 6_200_000)]
    assert db.profiles.for_household(OURS, 2025) == [_profile(alex, 2, year=2025)]
    assert db.profiles.for_household(THEIRS, 2026) == [_profile(other)]
    assert db.profiles.for_household(OURS, 2024) == []


@pytest.mark.parametrize("pct", ["0.11", "0.060", "0", "0.1234567890123456789012345"])
def test_a_contribution_rate_comes_back_digit_for_digit(db: Repositories, pct: str) -> None:
    alex = _user(db)
    profile = IncomeProfile(alex.id, 2026, Money(1), "OK", Decimal(pct), RetirementType.TRADITIONAL)
    db.profiles.save(profile)
    [loaded] = db.profiles.for_household(OURS, 2026)
    assert loaded == profile
    assert str(loaded.retirement_pct) == pct


# --- Accounts -----------------------------------------------------------------------


def test_linked_accounts_are_stored_with_the_encrypted_token(db: Repositories) -> None:
    alex, other = _user(db, "alex"), _user(db, "kim", THEIRS)
    linked = [LinkedAccount("a", "Checking"), LinkedAccount("b", "Card")]
    added = db.accounts.add_linked(OURS, alex.id, SourceKind.PLAID, linked, b"\x00token")
    theirs = _account(db, other)
    assert [(a.external_ref, a.name) for a in added] == [("a", "Checking"), ("b", "Card")]
    assert {(a.household_id, a.owner_id, a.source) for a in added} == {
        (OURS, alex.id, SourceKind.PLAID)
    }
    assert db.accounts.in_household(OURS) == added
    assert db.accounts.in_household(THEIRS) == [theirs]
    assert db.accounts.get(added[1].id) == added[1]
    assert [db.accounts.access_token(a.id) for a in added] == [b"\x00token"] * 2
    assert db.accounts.access_token(theirs.id) == b"encrypted"


def test_linking_an_account_twice_is_an_error_and_stores_nothing(db: Repositories) -> None:
    alex = _user(db)
    first = _account(db, alex, "a")
    again = [LinkedAccount("new", "New"), LinkedAccount("a", "Card a")]
    with pytest.raises(ValueError, match="already linked"):
        db.accounts.add_linked(OURS, alex.id, SourceKind.PLAID, again, b"other")
    assert db.accounts.in_household(OURS) == [first]
    assert db.accounts.access_token(first.id) == b"encrypted"


def test_an_account_cannot_belong_to_someone_from_another_household(db: Repositories) -> None:
    other = _user(db, "kim", THEIRS)
    with pytest.raises(LookupError, match="user"):
        db.accounts.add_linked(OURS, other.id, SourceKind.PLAID, [LinkedAccount("a", "A")], b"x")
    assert db.accounts.in_household(OURS) == []


# --- Budgets ------------------------------------------------------------------------


def test_a_budget_is_saved_per_category_and_month(db: Repositories) -> None:
    rent, car = _category(db, "Rent"), _category(db, "Car")
    their_rent = Budget(THEIRS, _category(db, "Rent", THEIRS), MARCH, Money(5))
    march = [Budget(OURS, rent, MARCH, Money(150_000)), Budget(OURS, car, MARCH, Money(0))]
    others = [
        Budget(OURS, rent, YearMonth(2026, 4), Money(3)),
        Budget(OURS, rent, YearMonth(2025, 3), Money(4)),
    ]
    for budget in [Budget(OURS, rent, MARCH, Money(1)), *march, *others, their_rent]:
        db.budgets.save(budget)  # the first is replaced by march[0]
    assert db.budgets.for_month(OURS, MARCH) == march
    assert db.budgets.for_month(OURS, YearMonth(2026, 4)) == others[:1]
    assert db.budgets.for_month(OURS, YearMonth(2025, 3)) == others[1:]
    assert db.budgets.for_month(THEIRS, MARCH) == [their_rent]
    assert db.budgets.for_month(OURS, YearMonth(2026, 5)) == []


def test_a_budget_cannot_use_another_households_category(db: Repositories) -> None:
    theirs = _category(db, "Rent", THEIRS)
    with pytest.raises(ValueError, match="category"):
        db.budgets.save(Budget(OURS, theirs, MARCH, Money(1)))
    assert db.budgets.for_month(OURS, MARCH) == []


# --- Transactions -------------------------------------------------------------------


def test_a_transaction_takes_its_owner_and_source_from_the_account(db: Repositories) -> None:
    account = _account(db, _user(db))
    groceries = _category(db, "Groceries")
    assert db.transactions.upsert_many(account, [_incoming()], {"t1": groceries}) == 1
    [stored] = db.transactions.list_for_month(OURS, MARCH)
    assert (stored.account_id, stored.owner_id, stored.source) == (
        account.id,
        account.owner_id,
        SourceKind.PLAID,
    )
    assert (stored.external_id, stored.posted, stored.amount) == (
        "t1",
        date(2026, 3, 15),
        Money(1234),
    )
    assert (stored.merchant, stored.description) == ("Shop", "SHOP 42")
    assert stored.category_id == groceries


@pytest.mark.parametrize("cents", [-1, 0, 1, 2**53 + 1, -(2**63), 2**63 - 1])
def test_amounts_are_exact_to_the_cent(db: Repositories, cents: int) -> None:
    db.transactions.upsert_many(_account(db, _user(db)), [_incoming(cents=cents)], {})
    [stored] = db.transactions.list_for_month(OURS, MARCH)
    assert stored.amount == Money(cents)


def test_syncing_again_updates_instead_of_duplicating(db: Repositories) -> None:
    account = _account(db, _user(db))
    db.transactions.upsert_many(account, [_incoming("a", 1), _incoming("b", 2)], {})
    before = {t.external_id: t.id for t in db.transactions.list_for_month(OURS, MARCH)}
    changed = IncomingTransaction("a", date(2026, 3, 20), Money(9), "New shop", "NEW", None)
    assert db.transactions.upsert_many(account, [changed, _incoming("c", 3)], {}) == 2
    after = {t.external_id: t for t in db.transactions.list_for_month(OURS, MARCH)}
    assert after.keys() == {"a", "b", "c"}
    assert {key: after[key].id for key in before} == before
    a = after["a"]
    assert (a.posted, a.amount, a.merchant, a.description) == (
        date(2026, 3, 20),
        Money(9),
        "New shop",
        "NEW",
    )


def test_two_syncs_at_once_store_each_transaction_once(db: Repositories) -> None:
    # The UI runs services in threads, and either partner can press "Sync now".
    account = _account(db, _user(db))
    start = Barrier(2)

    def sync(batch: list[IncomingTransaction]) -> int:
        start.wait()
        return db.transactions.upsert_many(account, batch, {})

    rounds = [[_incoming(f"{n}-{i}") for i in range(5)] for n in range(20)]
    with ThreadPoolExecutor(2) as pool:
        for batch in rounds:
            assert list(pool.map(sync, [batch, batch])) == [5, 5]
    assert len(db.transactions.list_for_month(OURS, MARCH)) == 100


def test_the_same_id_twice_in_one_batch_keeps_the_last(db: Repositories) -> None:
    account = _account(db, _user(db))
    batch = [_incoming("a", 1), _incoming("a", 2)]
    assert db.transactions.upsert_many(account, batch, {}) == 1
    assert [t.amount for t in db.transactions.list_for_month(OURS, MARCH)] == [Money(2)]


def test_an_empty_batch_is_fine(db: Repositories) -> None:
    account = _account(db, _user(db))
    assert db.transactions.upsert_many(account, [], {}) == 0
    assert db.transactions.remove_by_external_ids(account.id, []) == 0


def test_two_accounts_can_use_the_same_external_id(db: Repositories) -> None:
    alex = _user(db)
    first, second = _account(db, alex, "a"), _account(db, alex, "b")
    db.transactions.upsert_many(first, [_incoming("same", 1)], {})
    db.transactions.upsert_many(second, [_incoming("same", 2)], {})
    assert db.transactions.remove_by_external_ids(first.id, ["same", "unknown"]) == 1
    [left] = db.transactions.list_for_month(OURS, MARCH)
    assert (left.account_id, left.amount) == (second.id, Money(2))


def test_a_sync_updates_an_automatic_category_but_never_a_chosen_one(db: Repositories) -> None:
    account = _account(db, _user(db))
    car, rent, groceries = (_category(db, name) for name in ("Car", "Rent", "Groceries"))
    batch = [_incoming(key) for key in ("auto", "missing", "chosen", "cleared")]
    automatic: dict[str, CategoryId | None] = {t.external_id: car for t in batch}
    db.transactions.upsert_many(account, batch, automatic)
    ids = {t.external_id: t.id for t in db.transactions.list_for_month(OURS, MARCH)}
    db.transactions.set_category(ids["chosen"], rent)
    db.transactions.set_category(ids["cleared"], None)

    again: dict[str, CategoryId | None] = dict.fromkeys(("auto", "chosen", "cleared"), groceries)
    db.transactions.upsert_many(account, batch, again)
    stored = {t.external_id: t.category_id for t in db.transactions.list_for_month(OURS, MARCH)}
    assert stored == {"auto": groceries, "missing": car, "chosen": rent, "cleared": None}


@pytest.mark.parametrize(
    ("month", "inside", "outside"),
    [
        (MARCH, [date(2026, 3, 1), date(2026, 3, 31)], [date(2026, 2, 28), date(2026, 4, 1)]),
        (
            YearMonth(2026, 12),
            [date(2026, 12, 1), date(2026, 12, 31)],
            [date(2026, 11, 30), date(2027, 1, 1), date(2025, 12, 15)],
        ),
        (
            YearMonth(2028, 2),
            [date(2028, 2, 1), date(2028, 2, 29)],
            [date(2028, 1, 31), date(2028, 3, 1)],
        ),
    ],
)
def test_a_month_runs_from_its_first_to_its_last_day(
    db: Repositories, month: YearMonth, inside: list[date], outside: list[date]
) -> None:
    account = _account(db, _user(db))
    days = [*reversed(inside), *outside]
    batch = [_incoming(day.isoformat(), posted=day) for day in days]
    db.transactions.upsert_many(account, batch, {})
    assert [t.posted for t in db.transactions.list_for_month(OURS, month)] == inside


def test_transactions_are_listed_per_household_and_person(db: Repositories) -> None:
    alex, sam, other = _user(db, "alex"), _user(db, "sam"), _user(db, "kim", THEIRS)
    for cents, owner in enumerate((alex, sam, other), start=1):
        account = _account(db, owner, owner.username)
        db.transactions.upsert_many(account, [_incoming(cents=cents)], {})

    def amounts(household: HouseholdId, owner: UserId | None = None) -> list[int]:
        found = db.transactions.list_for_month(household, MARCH, owner)
        return [t.amount.cents for t in found]

    assert amounts(OURS) == [1, 2]
    assert amounts(OURS, alex.id) == [1]
    assert amounts(OURS, sam.id) == [2]
    assert amounts(THEIRS) == [3]
    assert amounts(OURS, other.id) == []
    assert amounts(OURS, UserId(0)) == []


def test_another_households_category_is_refused_and_nothing_changes(db: Repositories) -> None:
    account = _account(db, _user(db))
    car, theirs = _category(db, "Car"), _category(db, "Car", THEIRS)
    db.transactions.upsert_many(account, [_incoming("a", 1)], {"a": car})
    [before] = db.transactions.list_for_month(OURS, MARCH)
    with pytest.raises(ValueError, match="category"):
        db.transactions.set_category(before.id, theirs)
    with pytest.raises(ValueError, match="category"):
        db.transactions.upsert_many(account, [_incoming("a", 2), _incoming("b", 3)], {"b": theirs})
    assert db.transactions.list_for_month(OURS, MARCH) == [before]


def test_an_account_claiming_another_household_is_refused(db: Repositories) -> None:
    real = _account(db, _user(db, "kim", THEIRS))
    forged = Account(real.id, OURS, real.owner_id, real.name, real.source, real.external_ref)
    with pytest.raises(LookupError, match="account"):
        db.transactions.upsert_many(forged, [_incoming()], {})
    assert db.transactions.list_for_month(THEIRS, MARCH) == []


def test_each_account_keeps_its_own_cursor(db: Repositories) -> None:
    alex = _user(db)
    first, second = _account(db, alex, "a"), _account(db, alex, "b")
    assert db.transactions.get_cursor(first.id) is None
    db.transactions.set_cursor(first.id, "one")
    db.transactions.set_cursor(first.id, "two")
    assert db.transactions.get_cursor(first.id) == "two"
    assert db.transactions.get_cursor(second.id) is None


# --- Every repository ---------------------------------------------------------------


def test_an_unknown_id_is_a_lookup_error(db: Repositories) -> None:
    ghost = User(UserId(99), OURS, "ghost", "Ghost")
    nothing = AccountId(99)
    account = Account(nothing, OURS, ghost.id, "None", SourceKind.PLAID, "none")
    for call in (
        lambda: db.households.get(NOWHERE),
        lambda: db.users.get(ghost.id),
        lambda: db.users.add(NOWHERE, "ghost", "Ghost", "hash"),
        lambda: db.profiles.save(_profile(ghost)),
        lambda: db.accounts.get(nothing),
        lambda: db.accounts.access_token(nothing),
        lambda: db.transactions.upsert_many(account, [_incoming()], {}),
        lambda: db.transactions.remove_by_external_ids(nothing, ["a"]),
        lambda: db.transactions.set_category(TransactionId(99), None),
        lambda: db.transactions.get_cursor(nothing),
        lambda: db.transactions.set_cursor(nothing, "one"),
    ):
        with pytest.raises(LookupError, match="no such"):
            call()


def test_data_is_still_there_after_a_restart(db: Repositories, engine: Engine) -> None:
    account = _account(db, _user(db))
    db.transactions.upsert_many(account, [_incoming()], {})
    db.transactions.set_cursor(account.id, "next")
    engine.dispose()
    reopened = make_engine(str(engine.url))
    try:
        again = _repositories(make_session_factory(reopened))
        assert again.accounts.in_household(OURS) == [account]
        assert len(again.transactions.list_for_month(OURS, MARCH)) == 1
        assert again.transactions.get_cursor(account.id) == "next"
    finally:
        reopened.dispose()
