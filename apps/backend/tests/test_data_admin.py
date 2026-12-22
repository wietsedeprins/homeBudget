"""Gegevensbeheer (Sprint 8): import ongedaan maken, rekening wissen, alles wissen, export.
Alle data is fictief."""

import csv
import io
from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_user
from app.core.passwords import hash_password
from app.main import create_app
from app.models import (
    Account,
    AuditLog,
    Budget,
    Category,
    Import,
    Notification,
    RecurringTransaction,
    SavingsGoal,
    Transaction,
)
from tests.conftest import as_user
from tests.kbc_builder import EMPLOYER, MAIN, SAVINGS, Row, build, monthly

pytestmark = [pytest.mark.db]
PASSWORD = "fictief-wachtwoord-123"  # noqa: S105


@pytest.fixture
def web(clean_db: None) -> Iterator[TestClient]:
    """Aangemelde gebruiker met een echt wachtwoord (voor de bevestiging)."""
    app = create_app()
    app.dependency_overrides[require_user] = as_user(
        user_id=1, password_hash=hash_password(PASSWORD)
    )
    with TestClient(app) as c:
        yield c


def upload(client: TestClient, name: str, content: bytes) -> dict:
    r = client.post("/imports", files={"file": (name, content, "text/csv")})
    assert r.status_code == 201 and r.json()["status"] == "completed", r.json()
    return r.json()


def main_rows() -> list[Row]:
    rows = monthly(date(2026, 9, 25), 3, "2.500,00", "LOON", counterparty_iban=EMPLOYER)
    rows += monthly(date(2026, 9, 5), 3, "-17,99", "NETFLIX.COM")
    rows.append(Row(date(2026, 11, 20), "-40,00", '=HYPERLINK("x")', message="+31 test"))
    return rows


@pytest.fixture
def loaded(web: TestClient) -> TestClient:
    upload(web, "zicht.csv", build(main_rows()))
    upload(
        web,
        "spaar.csv",
        build([Row(date(2026, 11, 30), "100,00", "STORTING", account=SAVINGS)], "Spaarrekening"),
    )
    return web


def counts(session: Session) -> tuple[int, int, int]:
    return (
        session.scalar(select(func.count()).select_from(Transaction)) or 0,
        session.scalar(select(func.count()).select_from(Account)) or 0,
        session.scalar(select(func.count()).select_from(Import)) or 0,
    )


def test_undo_import_removes_its_rows_and_empty_accounts(
    loaded: TestClient, session: Session
) -> None:
    assert counts(session) == (8, 2, 2)
    spaar_id = session.scalars(select(Import.id).where(Import.filename == "spaar.csv")).one()
    r = loaded.post(f"/data/imports/{spaar_id}/undo")
    assert r.status_code == 200
    assert r.json() == {"transactions": 1, "accounts": 1, "imports": 1}
    session.expire_all()
    assert counts(session) == (7, 1, 1)
    assert loaded.post(f"/data/imports/{spaar_id}/undo").status_code == 404
    # Opnieuw importeren kan daarna gewoon.
    upload(
        loaded,
        "spaar.csv",
        build([Row(date(2026, 11, 30), "100,00", "STORTING", account=SAVINGS)], "Spaarrekening"),
    )
    session.expire_all()
    assert counts(session) == (8, 2, 2)
    audit = session.scalars(select(AuditLog).where(AuditLog.action == "import_undone")).one()
    assert audit.details == {"transactions": 1, "accounts": 1}


def test_delete_account_requires_password(loaded: TestClient, session: Session) -> None:
    main = session.scalars(select(Account).where(Account.name == "Zichtrekening")).one()
    goal = SavingsGoal(name="Reis", target_amount=1000, account_id=main.id)
    session.add(goal)
    session.commit()
    assert session.scalar(select(func.count()).select_from(RecurringTransaction))

    bad = loaded.post(f"/data/accounts/{main.id}/delete", json={"password": "fout"})
    assert bad.status_code == 403
    session.expire_all()
    assert counts(session) == (8, 2, 2)
    assert session.scalars(select(AuditLog).where(AuditLog.action == "confirm_failed")).one()

    r = loaded.post(f"/data/accounts/{main.id}/delete", json={"password": PASSWORD})
    assert r.json() == {"transactions": 7, "accounts": 1, "imports": 1}
    session.expire_all()
    assert counts(session) == (1, 1, 1)
    assert session.scalar(select(func.count()).select_from(RecurringTransaction)) == 0
    assert session.get(SavingsGoal, goal.id).account_id is None  # doel blijft, koppeling weg
    assert loaded.post("/data/accounts/9999/delete", json={"password": PASSWORD}).status_code == 404


def test_wipe_keeps_login_categories_and_budgets(loaded: TestClient, session: Session) -> None:
    category = session.scalars(select(Category).where(Category.kind == "expense")).first()
    session.add(Budget(category_id=category.id, amount=100, start_month=date(2026, 1, 1)))
    session.add(Notification(kind="x", severity="info", title="t", body="b", dedup_key="k"))
    session.commit()
    assert loaded.post("/data/wipe", json={"password": PASSWORD}).status_code == 422
    bad = loaded.post("/data/wipe", json={"password": "fout", "confirm": "ALLES WISSEN"})
    assert bad.status_code == 403
    r = loaded.post("/data/wipe", json={"password": PASSWORD, "confirm": "ALLES WISSEN"})
    assert r.json() == {"transactions": 8, "accounts": 2, "imports": 2}
    session.expire_all()
    assert counts(session) == (0, 0, 0)
    assert session.scalar(select(func.count()).select_from(Notification)) == 0
    assert session.scalar(select(func.count()).select_from(Budget)) == 1
    assert session.scalar(select(func.count()).select_from(Category))
    audit = session.scalars(select(AuditLog).where(AuditLog.action == "bank_data_wiped")).one()
    assert audit.details == {"transactions": 8, "accounts": 2, "imports": 2}


def test_export_csv(loaded: TestClient, session: Session) -> None:
    r = loaded.get("/data/export/transactions")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    text = r.content.decode("utf-8")
    assert text.startswith("\ufeffDatum;Valutadatum;Rekening")
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter=";"))
    assert len(rows) == 9
    loon = next(r for r in rows if r[4] == "LOON")
    assert loon[0] == "25/09/2026" and loon[9] == "2500,00" and loon[2] == "Zichtrekening"
    assert loon[3] == "BE** **** **** 7034"
    # Formules worden geneutraliseerd; bedragen niet.
    formula = next(r for r in rows if "HYPERLINK" in r[4])
    assert formula[4].startswith("'=") and formula[8] == "'+31 test" and formula[9] == "-40,00"
    assert MAIN not in text and SAVINGS not in text

    only = loaded.get(
        "/data/export/transactions",
        params={"account_kind": "checking", "date_from": "2026-11-01", "date_to": "2026-11-30"},
    )
    assert len(only.content.decode().strip().splitlines()) == 1 + 4  # LOON, NETFLIX, =..., STORTING
    assert session.scalars(select(AuditLog).where(AuditLog.action == "export")).first()


def test_data_routes_require_login(anon_client: TestClient) -> None:
    assert anon_client.get("/data/export/transactions").status_code == 401
    assert anon_client.post("/data/wipe", json={}).status_code == 401
