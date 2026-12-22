"""Gedeelde testfixtures.

Databasetests draaien tegen een aparte testdatabase (standaard ``<POSTGRES_DB>_test``) die
automatisch wordt aangemaakt. Is PostgreSQL niet bereikbaar, dan worden ``db``-tests
overgeslagen, tenzij ``FINANCEOS_REQUIRE_DB=1`` (dan falen ze).
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"

os.environ["POSTGRES_DB"] = os.environ.get(
    "POSTGRES_TEST_DB", os.environ.get("POSTGRES_DB", "financeos") + "_test"
)

os.environ.setdefault("FINANCEOS_SECRET_KEY", "test-only-secret-key")

from app.core.config import get_settings  # noqa: E402
from app.db.session import _session_factory, get_admin_engine, get_engine  # noqa: E402
from app.main import create_app  # noqa: E402


def _clear_caches() -> None:
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_admin_engine.cache_clear()
    _session_factory.cache_clear()


def _ensure_test_database() -> None:
    settings = get_settings()
    admin_url = settings.database_url.set(database="postgres")
    engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": settings.postgres_db},
            ).scalar()
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{settings.postgres_db}"'))
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    return cfg


@pytest.fixture(scope="session")
def database(alembic_config: Config) -> Iterator[None]:
    _clear_caches()
    try:
        _ensure_test_database()
    except OperationalError:
        if os.environ.get("FINANCEOS_REQUIRE_DB") == "1":
            raise
        pytest.skip("PostgreSQL niet bereikbaar (zet FINANCEOS_REQUIRE_DB=1 om te laten falen)")

    from alembic import command

    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")
    yield
    get_engine().dispose()
    get_admin_engine().dispose()


@pytest.fixture
def anon_client() -> Iterator[TestClient]:
    """Client zonder sessie (voor health- en authenticatietests)."""
    from app.api.auth import throttle
    from app.core.ratelimit import auth_limiter

    throttle.reset()
    auth_limiter.reset()
    with TestClient(create_app()) as c:
        yield c


TEST_HOUSEHOLD = 1


def as_user(
    household_id: int = TEST_HOUSEHOLD,
    role: str = "admin",
    member_id: int | None = None,
    user_id: int = 0,
    password_hash: str = "",
):  # type: ignore[no-untyped-def]
    """Override voor ``require_user``: aangemeld in ``household_id`` (zonder echte sessie)."""
    from fastapi import Depends

    from app.db.session import get_session
    from app.db.tenant import Viewer, set_household
    from app.models import User

    def override(session: Session = Depends(get_session)) -> User:  # noqa: B008
        set_household(session, household_id, Viewer(user_id, member_id))
        return User(
            id=user_id,
            username="test",
            household_id=household_id,
            role=role,
            member_id=member_id,
            password_hash=password_hash,
        )

    return override


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Client die als aangemelde beheerder van gezin 1 werkt (authenticatie: test_auth.py)."""
    from app.api.deps import require_user

    app = create_app()
    app.dependency_overrides[require_user] = as_user()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def clean_db(database: None) -> Iterator[None]:
    """Lege tabellen voor elke databasetest; enkel gezin 1 (met standaardcategorieën) blijft."""
    with get_admin_engine().begin() as conn:
        conn.execute(text("DELETE FROM households WHERE id <> 1"))
        conn.execute(
            text(
                "TRUNCATE transactions, imports, accounts, bank_connections, audit_logs, "
                "recurring_transactions, budgets, savings_goals, users, user_sessions, api_tokens, "
                "notifications, reports, job_runs, insight_dismissals, household_members, "
                "household_member_ibans, invitations, subscriptions, billing_events "
                "RESTART IDENTITY CASCADE"
            )
        )
        conn.execute(text("SELECT setval('households_id_seq', 1)"))
        # Standaardcategorieën en -regels (uit migratie 0003) blijven; de rest gaat weg.
        conn.execute(text("DELETE FROM categorization_rules WHERE NOT is_system"))
        conn.execute(text("UPDATE categorization_rules SET is_active = true, priority = 10"))
        conn.execute(text("DELETE FROM categories WHERE NOT is_system"))
        conn.execute(text("UPDATE household_settings SET split_mode = 'equal'"))
    yield


@pytest.fixture
def session(clean_db: None) -> Iterator[Session]:
    from app.db.tenant import set_household

    with _session_factory()() as s:
        set_household(s, TEST_HOUSEHOLD)
        yield s


@pytest.fixture
def kbc_basis() -> bytes:
    return (FIXTURES / "kbc" / "kbc_basis.csv").read_bytes()


def mcp_token(session: Session, username: str = "claude-test", member_id: int | None = None) -> str:
    """API-token voor een (nieuwe) gebruiker van gezin 1; commit."""
    from sqlalchemy import select

    from app.core.passwords import hash_password
    from app.models import User
    from app.services.tokens import create_token

    user = session.scalar(select(User).where(User.username == username))
    if user is None:
        user = User(
            username=username,
            password_hash=hash_password("fictief-wachtwoord-123"),
            household_id=TEST_HOUSEHOLD,
            role="admin",
            member_id=member_id,
        )
        session.add(user)
        session.flush()
    value = create_token(session, f"token-{username}", user)
    session.commit()
    return value
