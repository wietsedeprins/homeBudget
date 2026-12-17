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
from app.db.session import _session_factory, get_engine  # noqa: E402
from app.main import create_app  # noqa: E402


def _clear_caches() -> None:
    get_settings.cache_clear()
    get_engine.cache_clear()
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


@pytest.fixture
def anon_client() -> Iterator[TestClient]:
    """Client zonder sessie (voor health- en authenticatietests)."""
    from app.api.auth import throttle

    throttle.reset()
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Client die als aangemelde testgebruiker werkt (authenticatie zelf: test_auth.py)."""
    from app.api.deps import require_user
    from app.models import User

    app = create_app()
    app.dependency_overrides[require_user] = lambda: User(id=0, username="test")
    with TestClient(app) as c:
        yield c


@pytest.fixture
def clean_db(database: None) -> Iterator[None]:
    """Lege tabellen voor elke databasetest."""
    with get_engine().begin() as conn:
        conn.execute(
            text(
                "TRUNCATE transactions, imports, accounts, bank_connections, audit_logs, "
                "recurring_transactions, budgets, savings_goals, users, user_sessions, api_tokens, "
                "notifications, reports, job_runs, insight_dismissals, household_members, "
                "household_member_ibans "
                "RESTART IDENTITY CASCADE"
            )
        )
        # Standaardcategorieën en -regels (uit migratie 0003) blijven; de rest gaat weg.
        conn.execute(text("DELETE FROM categorization_rules WHERE NOT is_system"))
        conn.execute(text("UPDATE categorization_rules SET is_active = true, priority = 10"))
        conn.execute(text("DELETE FROM categories WHERE NOT is_system"))
        conn.execute(text("UPDATE household_settings SET split_mode = 'equal'"))
    yield


@pytest.fixture
def session(clean_db: None) -> Iterator[Session]:
    with _session_factory()() as s:
        yield s


@pytest.fixture
def kbc_basis() -> bytes:
    return (FIXTURES / "kbc" / "kbc_basis.csv").read_bytes()
