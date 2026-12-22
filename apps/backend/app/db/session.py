"""Databaseverbinding en sessies.

De app-engine schakelt bij elke nieuwe verbinding naar de rol ``financeos_app`` (zonder
superuser-rechten), zodat Row Level Security altijd geldt; zie ``app/db/tenant.py``.
Migraties, back-ups en testopkuis gebruiken de beheer-engine zonder rolwissel.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

import app.db.tenant  # noqa: F401 – registreert de sessie-events
from app.core.config import get_settings
from app.db.tenant import set_household

APP_ROLE = "financeos_app"


@lru_cache
def get_engine() -> Engine:
    engine = create_engine(get_settings().database_url, pool_pre_ping=True)

    @event.listens_for(engine, "connect")
    def _app_role(dbapi_connection, _record) -> None:  # type: ignore[no-untyped-def]
        with dbapi_connection.cursor() as cursor:
            cursor.execute(f"SET ROLE {APP_ROLE}")
        dbapi_connection.commit()

    return engine


@lru_cache
def get_admin_engine() -> Engine:
    """Zonder rolwissel (beheer): enkel voor opkuis in tests en onderhoud, nooit voor verzoeken."""
    return create_engine(get_settings().database_url, pool_pre_ping=True)


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """FastAPI-dependency: één sessie per request (gezin wordt gezet bij het aanmelden)."""
    with _session_factory()() as session:
        yield session


@contextmanager
def household_session(household_id: int) -> Iterator[Session]:
    """Sessie voor één gezin zonder kijker (achtergrondtaken, CLI): het hele gezin."""
    with _session_factory()() as session:
        set_household(session, household_id)
        yield session


def household_ids() -> list[int]:
    from app.models import Household

    with _session_factory()() as session:
        return list(session.scalars(select(Household.id).order_by(Household.id)))
