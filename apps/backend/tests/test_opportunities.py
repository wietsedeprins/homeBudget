"""Besparingskansen en rekeningbeheer (Sprint 6). Alle data is fictief."""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.opportunities import last_complete_month
from app.main import create_app
from app.models import Account, AuditLog, Notification
from app.services.checks import check_savings_opportunities
from app.services.tokens import create_token
from tests.kbc_builder import EMPLOYER, MAIN, SAVINGS, Row, build, monthly

pytestmark = [pytest.mark.db]

RESTAURANTS = [
    "RESTAURANT ALFA", "RESTAURANT BRAVO", "RESTAURANT CHARLIE", "RESTAURANT DELTA",
    "RESTAURANT ECHO", "RESTAURANT FOXTROT", "RESTAURANT GOLF", "RESTAURANT HOTEL",
    "RESTAURANT INDIA", "RESTAURANT JULIET", "RESTAURANT KILO", "RESTAURANT LIMA",
]  # fmt: skip


def main_rows() -> list[Row]:
    rows = monthly(date(2026, 1, 25), 12, "2.500,00", "LOON", counterparty_iban=EMPLOYER)
    # Netflix: 13,99 tot november, 17,99 in december (prijsstijging).
    rows += monthly(date(2026, 1, 5), 11, "-13,99", "NETFLIX.COM")
    rows.append(Row(date(2026, 12, 5), "-17,99", "NETFLIX.COM"))
    rows += monthly(date(2026, 1, 8), 12, "-10,99", "SPOTIFY")
    # Horeca: 60 per maand t.e.m. september, daarna 120.
    for i in range(12):
        amount = "-60,00" if i < 9 else "-120,00"
        rows.append(Row(date(2026, i + 1, 15), amount, RESTAURANTS[i]))
    rows += [Row(date(2026, m, 28), "-12,00", "BEHEERSKOSTEN ZICHTREKENING") for m in (3, 6, 9, 12)]
    # Boodschappen bij dezelfde winkel: wisselend bedrag, mag geen "prijsstijging" geven.
    rows += [Row(date(2026, m, 12), f"-{100 + m},40", "COLRUYT") for m in range(1, 13)]
    rows.append(Row(date(2026, 12, 31), "-1,00", "PARKING"))  # december volledig
    return rows


def joint_rows() -> list[Row]:
    return [*monthly(date(2026, 1, 8), 12, "-10,99", "SPOTIFY", account=SAVINGS)] + [
        Row(date(2026, 12, 31), "-1,00", "PARKING", account=SAVINGS)
    ]


@pytest.fixture
def loaded(client: TestClient) -> TestClient:
    for name, content in (
        ("zicht.csv", build(main_rows())),
        ("gezamenlijk.csv", build(joint_rows(), account_name="Gezamenlijke rekening")),
    ):
        r = client.post("/imports", files={"file": (name, content, "text/csv")})
        assert r.status_code == 201 and r.json()["status"] == "completed", r.json()
    return client


def by_kind(report: dict) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for o in report["opportunities"]:
        out.setdefault(o["kind"], []).append(o)
    return out


def test_last_complete_month() -> None:
    assert last_complete_month(date(2026, 12, 31)) == date(2026, 12, 1)
    assert last_complete_month(date(2026, 12, 30)) == date(2026, 11, 1)
    assert last_complete_month(date(2028, 2, 29)) == date(2028, 2, 1)


@pytest.mark.usefixtures("clean_db")
def test_opportunities_are_exact_and_explained(loaded: TestClient) -> None:
    report = loaded.get("/savings/opportunities").json()
    assert report["period_start"] == "2026-01-01" and report["period_end"] == "2026-12-31"
    assert report["scope_label"] == "Alle rekeningen"
    kinds = by_kind(report)

    (dup,) = kinds["duplicate_subscription"]
    assert dup["yearly_saving"] == "131.88" and dup["confidence"] == "medium"
    assert "Spotify" in dup["title"].title() and "2 rekeningen" in dup["title"]
    assert any("Gezamenlijke rekening" in e["label"] for e in dup["evidence"])

    (overlap,) = kinds["subscription_overlap"]
    assert overlap["yearly_saving"] == "131.88"  # goedkoopste: Spotify 10,99 x 12
    assert overlap["evidence"][-1] == {
        "label": "Samen per jaar",
        "amount": "347.76",  # 17,99 x 12 + 10,99 x 12
        "text": None,
    }

    (price,) = kinds["price_increase"]
    assert price["yearly_saving"] == "48.00" and price["monthly_saving"] == "4.00"
    assert "€ 17,99" in price["explanation"] and "€ 13,99" in price["explanation"]

    (horeca,) = kinds["category_above_baseline"]
    assert horeca["title"].startswith("Horeca")
    assert (horeca["monthly_saving"], horeca["yearly_saving"]) == ("60.00", "720.00")
    amounts = {e["label"]: e["amount"] for e in horeca["evidence"]}
    assert amounts["December 2026"] == "120.00"
    assert amounts["Verschil per maand"] == "60.00"

    (bank,) = kinds["bank_costs"]
    assert bank["yearly_saving"] is None and "€ 48,00" in bank["title"]

    assert report["total_yearly"] == "1031.76"  # 131,88 + 131,88 + 48 + 720
    assert report["opportunities"][0]["kind"] == "category_above_baseline"  # grootste eerst
    assert report["method"] and report["dismissed_count"] == 0
    # Geen volledige rekeningnummers in het antwoord.
    assert MAIN not in str(report) and SAVINGS not in str(report)


@pytest.mark.usefixtures("clean_db")
def test_dismiss_and_restore(loaded: TestClient) -> None:
    report = loaded.get("/savings/opportunities").json()
    key = by_kind(report)["category_above_baseline"][0]["key"]
    assert loaded.post("/savings/opportunities/dismiss", json={"key": key}).json() == {"updated": 1}
    assert loaded.post("/savings/opportunities/dismiss", json={"key": key}).json() == {"updated": 0}
    after = loaded.get("/savings/opportunities").json()
    assert after["total_yearly"] == "311.76" and after["dismissed_count"] == 1
    assert after["opportunities"][-1]["key"] == key and after["opportunities"][-1]["dismissed"]
    loaded.post("/savings/opportunities/restore", json={"key": key})
    assert loaded.get("/savings/opportunities").json()["total_yearly"] == "1031.76"


@pytest.mark.usefixtures("clean_db")
def test_scope_per_account_and_hidden(loaded: TestClient) -> None:
    accounts = {a["name"]: a for a in loaded.get("/accounts").json()}
    joint = accounts["Gezamenlijke rekening"]
    assert joint["kind"] == "checking" and joint["is_hidden"] is False

    only_joint = loaded.get("/savings/opportunities", params={"account_id": joint["id"]}).json()
    assert only_joint["scope_label"] == "Gezamenlijke rekening"
    assert "duplicate_subscription" not in by_kind(only_joint)

    r = loaded.patch(
        f"/accounts/{joint['id']}", json={"name": "  Samen  rekening ", "kind": "joint"}
    )
    assert r.status_code == 200 and r.json()["name"] == "Samen rekening"
    assert r.json()["kind"] == "joint"
    joint_tx = loaded.get("/transactions", params={"account_kind": "joint", "limit": 500}).json()
    assert joint_tx["total"] == 13 and {t["account_id"] for t in joint_tx["items"]} == {joint["id"]}
    joint_rec = loaded.get("/recurring", params={"account_kind": "joint"}).json()
    assert [r["account_id"] for r in joint_rec] == [joint["id"]]
    assert len(loaded.get("/recurring").json()) > 1
    by_kind_param = loaded.get("/summary/monthly", params={"account_kind": "joint"}).json()
    assert by_kind_param["expenses"] == "11.99"  # Spotify 10,99 + parking 1,00

    assert loaded.patch(f"/accounts/{joint['id']}", json={"is_hidden": True}).status_code == 200
    report = loaded.get("/savings/opportunities").json()
    assert "duplicate_subscription" not in by_kind(report)
    summary = loaded.get("/summary/monthly").json()
    assert summary["expenses"] == "274.38"  # zichtrekening: 17,99 + 10,99 + 120 + 12 + 112,40 + 1
    budgets = loaded.get("/budgets/status", params={"account_kind": "joint"})
    assert budgets.status_code == 200  # verborgen rekening valt ook uit de soortkeuze

    assert loaded.patch("/accounts/999999", json={"name": "x"}).status_code == 404
    assert loaded.patch(f"/accounts/{joint['id']}", json={"kind": "crypto"}).status_code == 422
    assert loaded.get("/summary/monthly", params={"account_kind": "crypto"}).status_code == 422
    assert loaded.get("/summary/monthly", params={"account_id": 999999}).status_code == 422


@pytest.mark.usefixtures("clean_db")
def test_account_update_audit_has_no_names(loaded: TestClient, session: Session) -> None:
    account_id = loaded.get("/accounts").json()[0]["id"]
    loaded.patch(f"/accounts/{account_id}", json={"name": "Geheim potje"})
    log = session.scalars(select(AuditLog).where(AuditLog.action == "account_updated")).one()
    assert log.details == {"fields": ["name"]}


@pytest.mark.usefixtures("clean_db")
def test_savings_notifications_once(loaded: TestClient, session: Session) -> None:
    assert check_savings_opportunities(session) == 3  # alles vanaf € 50 per jaar
    session.commit()
    assert check_savings_opportunities(session) == 0
    titles = sorted(n.title for n in session.scalars(select(Notification)))
    assert all(t.startswith("Besparingskans: ") for t in titles)
    assert all(n.link == "/besparen" for n in session.scalars(select(Notification)))


@pytest.fixture
def mcp(session: Session) -> Iterator[TestClient]:
    value = create_token(session, "claude")
    session.commit()
    with TestClient(create_app(), headers={"Authorization": f"Bearer {value}"}) as c:
        yield c


@pytest.mark.usefixtures("clean_db")
def test_mcp_savings_tool_and_hidden_accounts(
    loaded: TestClient, mcp: TestClient, session: Session
) -> None:
    body = mcp.get("/mcp/savings-opportunities").json()
    assert body["total_yearly"] == "1031.76" and body["meta"]["period_end"] == "2026-12-31"
    assert "reken niets zelf uit" in body["instructions"]
    assert {o["kind"] for o in body["opportunities"]} >= {"price_increase", "bank_costs"}
    assert "key" not in body["opportunities"][0]

    joint = session.scalars(select(Account).where(Account.name == "Gezamenlijke rekening")).one()
    joint.is_hidden = True
    session.commit()
    balances = mcp.get("/mcp/balances").json()
    assert [a["name"] for a in balances["accounts"]] == ["Zichtrekening"]
    tx = mcp.get(
        "/mcp/transactions", params={"date_from": "2026-12-01", "date_to": "2026-12-31"}
    ).json()
    assert tx["total_matching"] == 7  # enkel de zichtrekening
    recurring = mcp.get("/mcp/recurring").json()
    assert sum(i["name"].upper() == "SPOTIFY" for i in recurring["items"]) == 1


def test_savings_routes_require_login(anon_client: TestClient) -> None:
    assert anon_client.get("/savings/opportunities").status_code == 401
    assert anon_client.patch("/accounts/1", json={"name": "x"}).status_code == 401


@pytest.mark.usefixtures("clean_db")
def test_empty_database(client: TestClient) -> None:
    report = client.get("/savings/opportunities").json()
    assert report["opportunities"] == [] and report["total_yearly"] == "0.00"
    assert report["period_start"] is None
