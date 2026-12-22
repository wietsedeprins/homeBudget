"""Fictieve demogegevens voor de testomgeving."""

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.imports.kbc import KbcCsvAdapter
from app.models import Account, Transaction
from app.services.demo import DEMO_FILENAME, DemoNotAllowedError, build_demo_csv, seed_demo


def test_demo_csv_parses_cleanly_and_is_labelled() -> None:
    data = build_demo_csv(date(2026, 12, 20))
    result = KbcCsvAdapter().parse(data)
    assert not result.errors
    assert len(result.transactions) > 12 * 10
    days = sorted(t.booking_date for t in result.transactions)
    assert days[0] >= date(2025, 12, 1) and days[-1] <= date(2026, 11, 30)
    assert "DEMO zichtrekening (fictief)" in data.decode()


@pytest.mark.db
def test_seed_demo_once_in_empty_database(session: Session) -> None:
    count = seed_demo(session, today=date(2026, 12, 20))
    assert count == session.scalar(select(func.count()).select_from(Transaction))
    account = session.scalars(select(Account)).one()
    assert account.name == "DEMO zichtrekening (fictief)"
    with pytest.raises(DemoNotAllowedError, match="lege"):
        seed_demo(session, today=date(2026, 12, 20))


@pytest.mark.db
def test_seed_demo_refused_in_production(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FINANCEOS_ENV", "production")
    get_settings.cache_clear()
    try:
        with pytest.raises(DemoNotAllowedError, match="productie"):
            seed_demo(session)
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
    assert not session.scalar(select(func.count()).select_from(Transaction))


def test_health_reports_environment(anon_client: TestClient) -> None:
    assert anon_client.get("/health").json()["environment"] == get_settings().financeos_env
    assert DEMO_FILENAME.startswith("demo-")
