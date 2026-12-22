"""Gezinscontext van een databasesessie (Sprint 11).

Twee lagen:

1. **Scheiding tussen gezinnen** – in PostgreSQL. De app werkt als rol ``financeos_app``
   (``SET ROLE`` bij elke nieuwe verbinding, zie ``app/db/session.py``); Row Level Security laat
   enkel rijen zien waarvan ``household_id`` gelijk is aan ``app.household_id``. Die instelling
   wordt bij het begin van elke transactie gezet uit ``session.info``. Zonder gezin ziet de app
   niets en kan ze niets schrijven (fail closed).
2. **Privé-rekeningen binnen een gezin** – in SQLAlchemy. Is er een *kijker* (de aangemelde
   gebruiker of het API-token), dan krijgen alle ORM-queries op rekeningen, verrichtingen en
   terugkerende betalingen automatisch een filter: gedeelde rekeningen plus de privé-rekeningen
   van het gezinslid van die gebruiker. ``all_accounts()`` schakelt dat filter tijdelijk uit
   voor aggregaten (gezinsoverzicht) en voor beheeracties (import, verwijderen).

Achtergrondtaken en de CLI hebben geen kijker: zij zien het hele gezin.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import wraps

from sqlalchemy import Connection, event, or_, select
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

HOUSEHOLD_KEY = "financeos_household_id"
VIEWER_KEY = "financeos_viewer"
ALL_ACCOUNTS_KEY = "financeos_all_accounts"


@dataclass(frozen=True)
class Viewer:
    """Wie kijkt: ``member_id`` = gekoppeld gezinslid (``None``: enkel gedeelde rekeningen)."""

    user_id: int | None
    member_id: int | None


def _apply(connection: Connection, household_id: int) -> None:
    connection.exec_driver_sql(
        "SELECT set_config('app.household_id', %s, true)", (str(household_id),)
    )


def set_household(session: Session, household_id: int, viewer: Viewer | None = None) -> None:
    """Koppel de sessie aan een gezin (en eventueel een kijker), ook voor de lopende transactie."""
    session.info[HOUSEHOLD_KEY] = household_id
    if viewer is not None:
        session.info[VIEWER_KEY] = viewer
    else:
        session.info.pop(VIEWER_KEY, None)
    if session.in_transaction():
        _apply(session.connection(), household_id)


def current_household(session: Session) -> int | None:
    return session.info.get(HOUSEHOLD_KEY)


def current_viewer(session: Session) -> Viewer | None:
    return session.info.get(VIEWER_KEY)


@contextmanager
def all_accounts(session: Session) -> Iterator[Session]:
    """Tijdelijk alle rekeningen van het gezin (enkel voor aggregaten en beheeracties)."""
    previous = session.info.get(ALL_ACCOUNTS_KEY, False)
    session.info[ALL_ACCOUNTS_KEY] = True
    try:
        yield session
    finally:
        session.info[ALL_ACCOUNTS_KEY] = previous


def household_wide[**P, R](func: Callable[P, R]) -> Callable[P, R]:
    """Decorator: de functie (eerste argument = sessie) werkt op alle rekeningen van het gezin.

    Voor import, verwerking (categorisatie, terugkerende betalingen) en gezinsbrede beheeracties.
    """

    @wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        session = args[0] if args else kwargs["session"]
        if not isinstance(session, Session):
            raise TypeError("Eerste argument moet een sessie zijn.")
        with all_accounts(session):
            return func(*args, **kwargs)

    return wrapper


@event.listens_for(Session, "after_begin")
def _set_household_on_begin(session: Session, _transaction: object, connection: Connection) -> None:
    household_id = session.info.get(HOUSEHOLD_KEY)
    if household_id is not None:
        _apply(connection, household_id)


@event.listens_for(Session, "do_orm_execute")
def _private_accounts_filter(state: ORMExecuteState) -> None:
    viewer: Viewer | None = state.session.info.get(VIEWER_KEY)
    if viewer is None or state.session.info.get(ALL_ACCOUNTS_KEY):
        return
    if not (state.is_select or state.is_update or state.is_delete):
        return
    if state.is_column_load or state.is_relationship_load:
        return
    from app.models import Account, RecurringTransaction, Transaction

    # -1 bestaat nooit: zonder gekoppeld gezinslid enkel gedeelde rekeningen.
    member = viewer.member_id if viewer.member_id is not None else -1

    state.statement = state.statement.options(
        with_loader_criteria(
            Account,
            lambda cls: or_(cls.visibility == "shared", cls.owner_member_id == member),
            include_aliases=True,
        ),
        with_loader_criteria(
            Transaction,
            lambda cls: cls.account_id.in_(
                select(Account.id).where(
                    or_(Account.visibility == "shared", Account.owner_member_id == member)
                )
            ),
            include_aliases=True,
        ),
        with_loader_criteria(
            RecurringTransaction,
            lambda cls: cls.account_id.in_(
                select(Account.id).where(
                    or_(Account.visibility == "shared", Account.owner_member_id == member)
                )
            ),
            include_aliases=True,
        ),
    )
