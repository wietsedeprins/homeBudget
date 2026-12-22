"""Read-only MCP-endpoints: token, dataminimalisatie en exacte cijfers. Alle data is fictief."""

import re
from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.insights import category_changes
from app.analytics.summaries import CategoryTotal
from app.api.deps import require_mcp_token
from app.api.mcp import minimize_description
from app.cli import main as cli_main
from app.core.formatting import money
from app.main import create_app
from app.models import ApiToken
from tests.conftest import mcp_token
from tests.kbc_builder import EMPLOYER, LANDLORD, MAIN, SAVINGS, Row, build, monthly
from tests.routes import api_routes

MCP_PATHS = {
    "/mcp/balances",
    "/mcp/transactions",
    "/mcp/summary/monthly",
    "/mcp/spending/categories",
    "/mcp/recurring",
    "/mcp/budgets",
    "/mcp/savings",
    "/mcp/insights",
    "/mcp/report/monthly",
    "/mcp/savings-opportunities",
    "/mcp/cashflow-forecast",
    "/mcp/household",
}


def test_mcp_routes_are_read_only_and_token_protected() -> None:
    mcp_routes = [r for r in api_routes(create_app()) if r.path.startswith("/mcp")]
    assert {r.path for r in mcp_routes} == MCP_PATHS
    for r in mcp_routes:
        assert r.methods == {"GET"}, r.path
        assert require_mcp_token in r.dependency_calls, r.path


def test_minimize_description_and_money_format() -> None:
    assert minimize_description("BETALING DEBETKAART 4871049912345678 COLRUYT") == (
        "BETALING DEBETKAART … COLRUYT"
    )
    assert len(minimize_description("X" * 200)) == 80
    assert money(Decimal("-1234.5")) == "-€ 1.234,50"
    assert money(Decimal("0")) == "€ 0,00"


def test_category_changes_thresholds() -> None:
    cur = [
        CategoryTotal(1, "Boodschappen", "expense", Decimal("-400.00"), 5),
        CategoryTotal(2, "Horeca", "expense", Decimal("-110.00"), 2),
        CategoryTotal(3, "Wonen", "expense", Decimal("-850.00"), 1),
    ]
    prev = [
        CategoryTotal(1, "Boodschappen", "expense", Decimal("-300.00"), 5),
        CategoryTotal(2, "Horeca", "expense", Decimal("-100.00"), 2),  # +10: te klein
        CategoryTotal(3, "Wonen", "expense", Decimal("-800.00"), 1),  # +50 maar 6 %: te klein
        CategoryTotal(4, "Kleding", "expense", Decimal("-90.00"), 1),  # verdwenen: -90
    ]
    insights = category_changes(cur, prev, "EUR")
    assert [(i.kind, i.title.split(":")[0]) for i in insights] == [
        ("category_increase", "Boodschappen"),
        ("category_decrease", "Kleding"),
    ]
    assert insights[0].figures == {
        "current": "400.00",
        "previous": "300.00",
        "change": "100.00",
        "change_percent": "33.3",
    }


def dataset() -> bytes:
    rows = [
        *monthly(
            date(2026, 9, 25),
            3,
            "2650,00",
            "LOON",
            counterparty="WERKGEVER DEMO",
            counterparty_iban=EMPLOYER,
        ),
        *monthly(
            date(2026, 10, 1),
            3,
            "-850,00",
            "HUUR",
            counterparty="VERHUURDER DEMO",
            counterparty_iban=LANDLORD,
            message="Geheime mededeling appartement 3B",
        ),
        Row(
            date(2026, 10, 15),
            "-13,99",
            "BETALING DEBETKAART 4871049912345678 NETFLIX.COM",
            counterparty="NETFLIX",
        ),
        Row(
            date(2026, 11, 15),
            "-13,99",
            "BETALING DEBETKAART 4871049912345678 NETFLIX.COM",
            counterparty="NETFLIX",
        ),
        Row(
            date(2026, 12, 15),
            "-15,99",
            "BETALING DEBETKAART 4871049912345678 NETFLIX.COM",
            counterparty="NETFLIX",
        ),
        Row(date(2026, 11, 4), "-100,00", "COLRUYT GENT"),
        Row(date(2026, 12, 4), "-180,00", "COLRUYT GENT"),
        Row(date(2026, 12, 6), "-75,50", "DELHAIZE GENT"),
        Row(date(2026, 12, 2), "-500,00", "NAAR SPAARREKENING", counterparty_iban=SAVINGS),
    ]
    return build(rows)


@pytest.fixture
def mcp(session: Session) -> Iterator[TestClient]:
    value = mcp_token(session)
    with TestClient(create_app(), headers={"Authorization": f"Bearer {value}"}) as c:
        yield c


@pytest.fixture
def loaded(client: TestClient, mcp: TestClient) -> TestClient:
    r = client.post("/imports", files={"file": ("t.csv", dataset(), "text/csv")})
    assert r.json()["status"] == "completed", r.json()
    spaar = build(
        [
            Row(
                date(2026, 12, 2),
                "500,00",
                "VAN ZICHTREKENING",
                counterparty_iban=MAIN,
                account=SAVINGS,
                balance="6000,00",
            )
        ],
        account_name="Spaarrekening",
    )
    assert client.post("/imports", files={"file": ("s.csv", spaar, "text/csv")}).status_code == 201
    groceries = next(
        c["id"] for c in client.get("/categories").json() if c["name"] == "Boodschappen"
    )
    client.post(
        "/budgets", json={"category_id": groceries, "amount": "200.00", "start_month": "2026-12"}
    )
    client.post(
        "/savings-goals", json={"name": "Buffer", "target_amount": "10000.00", "account_id": 2}
    )
    return mcp


@pytest.mark.db
@pytest.mark.usefixtures("clean_db")
class TestMcpApi:
    def test_token_required_and_scoped(self, anon_client: TestClient, mcp: TestClient) -> None:
        assert anon_client.get("/mcp/balances").status_code == 401
        bad = {"Authorization": "Bearer fos_verzonnen"}
        assert anon_client.get("/mcp/balances", headers=bad).status_code == 401
        assert mcp.get("/mcp/balances").status_code == 200
        # Het token geeft geen toegang tot de gewone API of tot schrijfacties.
        assert mcp.get("/accounts").status_code == 401
        assert mcp.post("/categorize").status_code == 401
        assert mcp.post("/mcp/balances").status_code == 405

    def test_token_lifecycle_via_cli(
        self, session: Session, anon_client: TestClient, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert cli_main(["create-token", "claude"]) == 1  # nog geen gebruiker
        mcp_token(session, "beheerder")
        capsys.readouterr()
        assert cli_main(["create-token", "claude"]) == 0
        value = capsys.readouterr().out.splitlines()[-3]
        assert value.startswith("fos_")
        stored = session.scalars(select(ApiToken.token_hash)).all()
        assert value not in stored
        headers = {"Authorization": f"Bearer {value}"}
        assert anon_client.get("/mcp/savings", headers=headers).status_code == 200
        assert cli_main(["create-token", "claude"]) == 1  # bestaat al
        assert cli_main(["list-tokens"]) == 0
        listing = capsys.readouterr().out
        assert "claude" in listing and "actief" in listing and value not in listing
        assert cli_main(["revoke-token", "claude"]) == 0
        assert anon_client.get("/mcp/savings", headers=headers).status_code == 401
        assert cli_main(["revoke-token", "claude"]) == 1

    def test_balances(self, loaded: TestClient) -> None:
        body = loaded.get("/mcp/balances").json()
        assert body["meta"]["last_transaction_date"] == "2026-12-15"
        assert "geen live saldo" in body["meta"]["note"]
        assert body["totals"] == [
            {
                "currency": "EUR",
                "total": "6000.00",
                "accounts_included": 1,
                "accounts_without_balance": 1,
            }
        ]

    def test_transactions_are_minimized(self, loaded: TestClient) -> None:
        body = loaded.get("/mcp/transactions", params={"date_from": "2026-10-01"}).json()
        assert body["total_matching"] == 13 and body["returned"] == 13
        # Ruwe som van de gevonden verrichtingen (incl. de interne overboeking van 500).
        assert body["income_total"] == "5800.00"
        text = str(body)
        assert "4871049912345678" not in text and "Geheime" not in text
        assert not re.search(r"BE\d{2}|BE\*\*", text)  # geen (gemaskeerde) IBAN's
        netflix = next(i for i in body["items"] if i["counterparty"] == "NETFLIX")
        assert netflix["description"] == "BETALING DEBETKAART … NETFLIX.COM"

        groceries = loaded.get(
            "/mcp/transactions",
            params={"category": "boodschappen", "date_from": "2026-12-01", "order": "amount"},
        ).json()
        assert [i["amount"] for i in groceries["items"]] == ["-180.00", "-75.50"]
        assert groceries["expense_total"] == "255.50"
        assert groceries["meta"]["period_start"] == "2026-12-01"

        r = loaded.get("/mcp/transactions", params={"category": "Bestaat niet"})
        assert r.status_code == 422 and "Boodschappen" in r.json()["detail"]
        assert loaded.get("/mcp/transactions", params={"limit": 101}).status_code == 422

    def test_summary_spending_and_insights(self, loaded: TestClient) -> None:
        s = loaded.get("/mcp/summary/monthly").json()
        assert s["month"] == "2026-12" and s["partial_month"] is True
        assert (s["income"], s["expenses"]) == ("0.00", "1121.49")
        assert s["previous_net"] == "1686.01"

        sp = loaded.get("/mcp/spending/categories", params={"months": 2}).json()
        assert sp["meta"]["period_start"] == "2026-11-01"
        by = {c["category"]: c for c in sp["categories"]}
        assert by["Boodschappen"]["total"] == "355.50"
        assert by["Boodschappen"]["monthly_average"] == "177.75"
        assert sp["total_expenses"] == "2085.48"  # 963.99 (nov) + 1121.49 (dec)

        kinds = [i["kind"] for i in loaded.get("/mcp/insights").json()["insights"]]
        assert "negative_net" in kinds
        assert "budget_over" in kinds
        assert "price_change" in kinds
        assert "category_increase" in kinds

    def test_recurring_budgets_savings_report(self, loaded: TestClient) -> None:
        rec = loaded.get("/mcp/recurring").json()
        names = {i["name"] for i in rec["items"]}
        assert {"NETFLIX", "VERHUURDER DEMO", "WERKGEVER DEMO"} <= names
        netflix = next(i for i in rec["items"] if i["name"] == "NETFLIX")
        assert netflix["price_changed"] is True and netflix["previous_amount"] == "-13.99"
        assert rec["monthly_outgoing_estimate"] == "865.99"
        assert rec["monthly_incoming_estimate"] == "2650.00"

        (b,) = loaded.get("/mcp/budgets").json()["budgets"]
        assert (b["category"], b["spent"], b["status"]) == ("Boodschappen", "255.50", "over")

        (g,) = loaded.get("/mcp/savings").json()["goals"]
        assert (g["current_amount"], g["percent"]) == ("6000.00", "60.0")

        report = loaded.get("/mcp/report/monthly", params={"month": "2026-12"}).json()
        assert report["title"] == "Maandrapport december 2026"
        # Huur heeft geen standaardregel: grootste post is "Zonder categorie" (850).
        assert report["top_expense_categories"][0]["category"] == "Zonder categorie"
        assert [r["name"] for r in report["recurring_changes"]] == ["NETFLIX"]
        assert report["data_quality"]["partial_month"] is True
        assert "reken niets uit" in report["instructions"]
