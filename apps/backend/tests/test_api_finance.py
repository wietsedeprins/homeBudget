"""API-tests Finance Engine. Alle data is fictief."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from tests.kbc_builder import EMPLOYER, LANDLORD, Row, build, monthly

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("clean_db")]


def upload(client: TestClient, rows: list[Row]) -> dict:
    r = client.post("/imports", files={"file": ("t.csv", build(rows), "text/csv")})
    assert r.status_code == 201 and r.json()["status"] == "completed", r.json()
    return r.json()


def category_id(client: TestClient, name: str) -> int:
    return next(c["id"] for c in client.get("/categories").json() if c["name"] == name)


def tx_by_desc(client: TestClient, desc: str) -> dict:
    items = client.get("/transactions", params={"q": desc, "limit": 500}).json()["items"]
    return next(t for t in items if t["description"] == desc)


def test_categories_crud(client: TestClient) -> None:
    cats = client.get("/categories").json()
    assert len(cats) == 21 and all(c["is_system"] for c in cats)

    r = client.post(
        "/categories", json={"name": "Huisdieren", "kind": "expense", "color": "#aabbcc"}
    )
    assert r.status_code == 201
    new_id = r.json()["id"]
    assert (
        client.post("/categories", json={"name": "Huisdieren", "kind": "expense"}).status_code
        == 409
    )
    assert client.post("/categories", json={"name": "X", "kind": "foo"}).status_code == 422
    assert client.patch(f"/categories/{new_id}", json={"name": "Dieren"}).json()["name"] == "Dieren"
    assert client.delete(f"/categories/{category_id(client, 'Wonen')}").status_code == 400
    assert client.delete(f"/categories/{new_id}").status_code == 204


def test_manual_category_with_rule_applies_to_similar(client: TestClient) -> None:
    upload(
        client,
        [
            Row(date(2026, 11, 1), "-850,00", "HUUR NOVEMBER", counterparty_iban=LANDLORD),
            Row(date(2026, 12, 1), "-850,00", "HUUR DECEMBER", counterparty_iban=LANDLORD),
        ],
    )
    nov = tx_by_desc(client, "HUUR NOVEMBER")
    assert nov["category_id"] is None
    housing = category_id(client, "Wonen")

    r = client.patch(
        f"/transactions/{nov['id']}", json={"category_id": housing, "create_rule": True}
    )
    assert r.status_code == 200
    assert (r.json()["category_id"], r.json()["category_source"]) == (housing, "manual")
    dec = tx_by_desc(client, "HUUR DECEMBER")
    assert (dec["category_id"], dec["category_source"]) == (housing, "rule")

    rules = [r for r in client.get("/rules").json() if not r["is_system"]]
    assert rules[0]["field"] == "counterparty_iban"
    assert rules[0]["pattern"] == "BE** **** **** 6769"  # nooit de HMAC

    # Terug naar automatisch: de nieuwe regel geldt dan ook voor november
    r = client.patch(f"/transactions/{nov['id']}", json={"category_id": None})
    assert (r.json()["category_id"], r.json()["category_source"]) == (housing, "rule")

    filtered = client.get("/transactions", params={"category_id": housing}).json()
    assert filtered["total"] == 2
    assert client.get("/transactions", params={"uncategorized": True}).json()["total"] == 0


def test_rule_crud_recategorizes(client: TestClient) -> None:
    upload(client, [Row(date(2026, 12, 1), "-30,00", "KAPPER JANSSENS")])
    leisure = category_id(client, "Vrije tijd")
    r = client.post(
        "/rules",
        json={
            "category_id": leisure,
            "field": "description",
            "pattern": "kapper",
            "amount_sign": "debit",
        },
    )
    assert r.status_code == 201
    rule_id = r.json()["id"]
    assert tx_by_desc(client, "KAPPER JANSSENS")["category_id"] == leisure

    client.patch(f"/rules/{rule_id}", json={"is_active": False})
    assert tx_by_desc(client, "KAPPER JANSSENS")["category_id"] is None
    client.patch(f"/rules/{rule_id}", json={"is_active": True})
    assert client.delete(f"/rules/{rule_id}").status_code == 204
    assert tx_by_desc(client, "KAPPER JANSSENS")["category_id"] is None


def test_iban_rule_validation_and_masking(client: TestClient) -> None:
    salary = category_id(client, "Loon & uitkeringen")
    bad = client.post(
        "/rules", json={"category_id": salary, "field": "counterparty_iban", "pattern": "nope"}
    )
    assert bad.status_code == 422
    ok = client.post(
        "/rules",
        json={
            "category_id": salary,
            "field": "counterparty_iban",
            "pattern": "BE62 5100 0754 7061",
        },
    )
    assert ok.status_code == 201
    assert ok.json()["pattern"] == "BE** **** **** 7061"
    assert EMPLOYER not in str(client.get("/rules").json())


def test_recurring_endpoints(client: TestClient) -> None:
    upload(client, monthly(date(2026, 7, 5), 6, "-9,99", "SPOTIFY P12345", counterparty="SPOTIFY"))
    (rec,) = client.get("/recurring").json()
    assert (rec["name"], rec["frequency"], rec["average_amount"]) == ("SPOTIFY", "monthly", "-9.99")
    assert rec["price_changed"] is False

    r = client.patch(f"/recurring/{rec['id']}", json={"status": "ignored"})
    assert r.json()["status"] == "ignored"
    assert client.get("/recurring").json() == []
    assert len(client.get("/recurring", params={"status": "ignored"}).json()) == 1
    assert client.get("/transactions", params={"recurring": True}).json()["total"] == 0


def test_budgets_api(client: TestClient) -> None:
    upload(client, [Row(date(2026, 12, 3), "-120,00", "DELHAIZE")])
    groceries = category_id(client, "Boodschappen")
    r = client.post(
        "/budgets", json={"category_id": groceries, "amount": "150.00", "start_month": "2026-01"}
    )
    assert r.status_code == 201
    budget_id = r.json()["id"]
    assert (
        client.post(
            "/budgets", json={"category_id": groceries, "amount": "1", "start_month": "2026-01"}
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/budgets", json={"category_id": groceries, "amount": "1.234", "start_month": "2026-02"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/budgets", json={"category_id": groceries, "amount": "-5", "start_month": "2026-02"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/budgets", json={"category_id": groceries, "amount": "5", "start_month": "2026-13"}
        ).status_code
        == 422
    )
    salary = category_id(client, "Loon & uitkeringen")
    assert (
        client.post(
            "/budgets", json={"category_id": salary, "amount": "5", "start_month": "2026-02"}
        ).status_code
        == 400
    )

    (status,) = client.get("/budgets/status").json()  # standaard: maand van de laatste gegevens
    assert status["month"] == "2026-12-01"
    assert (status["spent"], status["remaining"], status["percent_used"]) == (
        "120.00",
        "30.00",
        "80.0",
    )
    assert status["status"] == "warning"

    client.patch(f"/budgets/{budget_id}", json={"amount": "100.00"})
    assert client.get("/budgets/status", params={"month": "2026-12"}).json()[0]["status"] == "over"
    assert client.delete(f"/budgets/{budget_id}").status_code == 204


def test_savings_goals_api(client: TestClient) -> None:
    r = client.post(
        "/savings-goals",
        json={"name": "Auto", "target_amount": "8000.00", "manual_amount": "2000.00"},
    )
    assert r.status_code == 201
    goal = r.json()
    assert (goal["percent"], goal["remaining"], goal["source"]) == ("25.0", "6000.00", "manual")
    assert (
        client.post("/savings-goals", json={"name": "X", "target_amount": "0"}).status_code == 422
    )
    assert (
        client.post(
            "/savings-goals", json={"name": "X", "target_amount": "5", "manual_amount": "-1"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/savings-goals", json={"name": "X", "target_amount": "5", "account_id": 999}
        ).status_code
        == 404
    )
    patched = client.patch(f"/savings-goals/{goal['id']}", json={"manual_amount": "8000.00"}).json()
    assert patched["percent"] == "100.0"
    assert len(client.get("/savings-goals").json()) == 1
    assert client.delete(f"/savings-goals/{goal['id']}").status_code == 204


def test_monthly_summary_api(client: TestClient) -> None:
    upload(
        client,
        [
            Row(date(2026, 11, 3), "-50,00", "DELHAIZE"),
            Row(date(2026, 11, 25), "2.000,00", "LOON", counterparty_iban=EMPLOYER),
            Row(date(2026, 12, 3), "-80,00", "DELHAIZE"),
            Row(date(2026, 12, 24), "2.000,00", "LOON", counterparty_iban=EMPLOYER),
        ],
    )
    s = client.get("/summary/monthly").json()
    assert s["month"] == "2026-12-01"
    assert (s["income"], s["expenses"], s["net"]) == ("2000.00", "80.00", "1920.00")
    assert (s["previous_income"], s["previous_expenses"]) == ("2000.00", "50.00")
    groceries = next(c for c in s["categories"] if c["name"] == "Boodschappen")
    assert (groceries["total"], groceries["previous_total"], groceries["change"]) == (
        "-80.00",
        "-50.00",
        "-30.00",
    )
    assert s["data"]["first_transaction_date"] == "2026-11-03"
    assert s["data"]["last_transaction_date"] == "2026-12-24"
    assert s["data"]["last_import_at"] is not None

    series = client.get("/summary/series", params={"months": 2}).json()
    assert [m["net"] for m in series["months"]] == ["1950.00", "1920.00"]
    assert client.get("/summary/monthly", params={"month": "2026-1"}).status_code == 422


def test_rerun_categorization_endpoint(client: TestClient) -> None:
    upload(client, [Row(date(2026, 12, 3), "-80,00", "DELHAIZE")])
    r = client.post("/categorize")
    assert r.status_code == 200
    assert r.json() == {"categorized_changed": 0, "recurring_found": 0}
