"""Cashflowvoorspelling (Sprint 7). Alle data is fictief.

Zichtrekening (vertrekpunt € 1.000,00 op 30/11/2026):
- loon + € 2.500 op de 25e, huur - € 900 op de 1e, Netflix - € 17,99 op de 5e (maandelijks);
- variabele uitgaven: € 900 over de 90 dagen tot het vertrekpunt = € 10 per dag;
- een eenmalige terugbetaling van + € 50 telt niet mee.
Spaarrekening: € 5.000,00, geen beweging. Derde rekening: zonder saldo-informatie.
"""

from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.forecast import cashflow_forecast, occurrence
from app.analytics.scope import AccountScope
from app.main import create_app
from app.models import Account, Notification
from app.services.checks import check_cashflow
from app.services.tokens import create_token
from tests.kbc_builder import EMPLOYER, LANDLORD, MAIN, SAVINGS, Row, build, monthly

pytestmark = [pytest.mark.db]
TODAY = date(2026, 12, 1)
OTHER = "BE71096123456769"  # fictief (zelfde voorbeeldnummer als LANDLORD)


def main_rows() -> list[Row]:
    rows = monthly(date(2026, 9, 25), 3, "2.500,00", "LOON", counterparty_iban=EMPLOYER)
    rows += monthly(date(2026, 9, 1), 3, "-900,00", "HUUR", counterparty_iban=LANDLORD)
    rows += monthly(date(2026, 9, 5), 3, "-17,99", "NETFLIX.COM")
    shops = ["WINKEL A", "WINKEL B", "WINKEL C", "WINKEL D", "WINKEL E"]
    rows += [Row(date(2026, 9 + i // 2, 10 + i * 3), "-150,00", s) for i, s in enumerate(shops)]
    rows.append(Row(date(2026, 11, 20), "-140,00", "WINKEL F"))
    rows.append(Row(date(2026, 11, 22), "50,00", "TERUGBETALING"))
    rows.append(Row(date(2026, 11, 30), "-10,00", "PARKING", balance="1.000,00"))
    return rows


@pytest.fixture
def loaded(client: TestClient) -> TestClient:
    files = (
        ("zicht.csv", build(main_rows())),
        (
            "spaar.csv",
            build(
                [Row(date(2026, 11, 30), "1,00", "INTEREST", account=SAVINGS, balance="5.000,00")],
                account_name="Spaarrekening",
            ),
        ),
        (
            "andere.csv",
            build([Row(date(2026, 11, 3), "-5,00", "KOFFIE", account=OTHER)], "Derde rekening"),
        ),
    )
    for name, content in files:
        r = client.post("/imports", files={"file": (name, content, "text/csv")})
        assert r.status_code == 201 and r.json()["status"] == "completed", r.json()
    accounts = {a["name"]: a for a in client.get("/accounts").json()}
    client.patch(f"/accounts/{accounts['Spaarrekening']['id']}", json={"kind": "savings"})
    return client


def ids(client: TestClient) -> dict[str, int]:
    return {a["name"]: a["id"] for a in client.get("/accounts").json()}


def test_occurrence_keeps_day_of_month() -> None:
    assert occurrence(date(2026, 1, 31), "monthly", 1) == date(2026, 2, 28)
    assert occurrence(date(2026, 1, 31), "monthly", 2) == date(2026, 3, 31)
    assert occurrence(date(2026, 11, 15), "quarterly", 1) == date(2027, 2, 15)
    assert occurrence(date(2026, 12, 28), "weekly", 1) == date(2027, 1, 4)
    assert occurrence(date(2024, 2, 29), "yearly", 1) == date(2025, 2, 28)


@pytest.mark.usefixtures("clean_db")
def test_forecast_30_days_is_exact(loaded: TestClient) -> None:
    main = ids(loaded)["Zichtrekening"]
    r = loaded.get("/forecast/cashflow", params={"days": 30, "account_id": main}).json()
    assert r["scope_label"] == "Zichtrekening"
    assert (r["start_date"], r["end_date"]) == ("2026-11-30", "2026-12-30")
    assert r["start_balance"] == "1000.00"
    assert r["expected_income"] == "2500.00"
    assert r["expected_fixed"] == "-917.99"  # huur + Netflix
    assert r["expected_variable"] == "-300.00"  # 30 dagen x € 10
    assert r["end_balance"] == "2282.01"  # 1000 + 2500 - 917,99 - 300
    # Laagste punt: de dag voor het loon (24/12): 1000 - 917,99 - 24 x 10.
    assert (r["lowest_balance"], r["lowest_date"]) == ("-157.99", "2026-12-24")
    assert len(r["points"]) == 31 and r["points"][0] == {"date": "2026-11-30", "balance": "1000.00"}
    assert {"date": "2026-12-01", "balance": "90.00"} in r["points"]

    assert [(e["date"], e["amount"]) for e in r["events"]] == [
        ("2026-12-01", "-900.00"),
        ("2026-12-05", "-17.99"),
        ("2026-12-25", "2500.00"),
    ]
    assert {e["account_label"] for e in r["events"]} == {"Zichtrekening"}

    (account,) = r["accounts"]
    assert account["variable_per_month"] == "-300.00"
    assert account["threshold"] == "0.00" and account["threshold_is_default"] is True
    # Onder € 0 vanaf 9/12: 1000 - 917,99 - 9 x 10 = -7,99.
    assert account["below_threshold_date"] == "2026-12-09"
    (warning,) = r["warnings"]
    assert warning["date"] == "2026-12-09" and warning["balance"] == "-157.99"
    assert r["method"]
    assert MAIN not in str(r)


@pytest.mark.usefixtures("clean_db")
def test_forecast_90_days_and_total(loaded: TestClient) -> None:
    main = ids(loaded)["Zichtrekening"]
    r = loaded.get("/forecast/cashflow", params={"account_id": main}).json()
    assert r["horizon_days"] == 90 and r["end_date"] == "2027-02-28"
    assert r["expected_income"] == "7500.00"
    assert r["expected_fixed"] == "-2753.97"  # 3 x 900 + 3 x 17,99
    assert r["expected_variable"] == "-900.00"
    assert r["end_balance"] == "4846.03"

    total = loaded.get("/forecast/cashflow", params={"days": 30}).json()
    assert total["scope_label"] == "Alle rekeningen"
    assert total["start_balance"] == "6000.00" and total["end_balance"] == "7282.01"
    assert total["lowest_balance"] == "4842.01"  # spaarrekening houdt het totaal positief
    assert [w["account_label"] for w in total["warnings"]] == ["Zichtrekening"]
    assert total["skipped"] == [
        {"label": "Derde rekening", "reason": "Geen saldo in de geïmporteerde gegevens."}
    ]
    savings = loaded.get("/forecast/cashflow", params={"account_kind": "savings"}).json()
    assert savings["end_balance"] == "5000.00" and savings["warnings"] == []


@pytest.mark.usefixtures("clean_db")
def test_threshold_and_hidden_accounts(loaded: TestClient) -> None:
    accounts = ids(loaded)
    main = accounts["Zichtrekening"]
    r = loaded.patch(f"/accounts/{main}", json={"low_balance_threshold": "200.00"})
    assert r.status_code == 200 and r.json()["low_balance_threshold"] == "200.00"
    fc = loaded.get("/forecast/cashflow", params={"days": 30, "account_id": main}).json()
    assert fc["accounts"][0]["below_threshold_date"] == "2026-12-01"  # 90 < 200
    assert fc["accounts"][0]["threshold_is_default"] is False

    assert (
        loaded.patch(f"/accounts/{main}", json={"low_balance_threshold": None}).json()[
            "low_balance_threshold"
        ]
        is None
    )
    for bad in ("1.234", "2000000"):
        r = loaded.patch(f"/accounts/{main}", json={"low_balance_threshold": bad})
        assert r.status_code == 422

    loaded.patch(f"/accounts/{accounts['Spaarrekening']}", json={"is_hidden": True})
    total = loaded.get("/forecast/cashflow", params={"days": 30}).json()
    assert total["start_balance"] == "1000.00"

    assert loaded.get("/forecast/cashflow", params={"days": 45}).status_code == 422
    assert loaded.get("/forecast/cashflow", params={"account_id": 9999}).status_code == 422


@pytest.mark.usefixtures("clean_db")
def test_rows_after_last_balance_roll_forward(loaded: TestClient) -> None:
    extra = build([Row(date(2026, 12, 3), "-25,00", "WINKEL G")], "Zichtrekening")
    r = loaded.post("/imports", files={"file": ("extra.csv", extra, "text/csv")})
    assert r.json()["status"] == "completed"
    main = ids(loaded)["Zichtrekening"]
    fc = loaded.get("/forecast/cashflow", params={"days": 30, "account_id": main}).json()
    assert (fc["start_date"], fc["start_balance"]) == ("2026-12-03", "975.00")
    # Huur (1/12) en Netflix (5/11 → 5/12) liggen nu deels vóór het vertrekpunt.
    assert [e["date"] for e in fc["events"]][:2] == ["2026-12-05", "2026-12-25"]


@pytest.mark.usefixtures("clean_db")
def test_stale_flag(loaded: TestClient, session: Session) -> None:
    assert cashflow_forecast(session, today=date(2026, 12, 20)).is_stale is False
    assert cashflow_forecast(session, today=date(2027, 2, 1)).is_stale is True


@pytest.mark.usefixtures("clean_db")
def test_cashflow_notification_once(loaded: TestClient, session: Session) -> None:
    assert check_cashflow(session, TODAY) == 1
    assert check_cashflow(session, TODAY) == 0
    session.commit()
    (n,) = session.scalars(select(Notification).where(Notification.kind == "cashflow"))
    assert n.title == "Saldo Zichtrekening dreigt onder € 0,00 te zakken"
    assert "09/12/2026" in n.body and "-€ 157,99" in n.body and n.link == "/cashflow"
    assert MAIN not in n.title + n.body
    # Verouderde gegevens: geen melding (daarvoor bestaat de importmelding).
    assert check_cashflow(session, date(2027, 3, 1)) == 0


@pytest.mark.usefixtures("clean_db")
def test_unnamed_account_label_uses_last_digits(loaded: TestClient, session: Session) -> None:
    account = session.scalars(select(Account).where(Account.name == "Zichtrekening")).one()
    account.name = None
    session.commit()
    report = cashflow_forecast(session, AccountScope((account.id,)), 30, TODAY)
    assert report.accounts[0].label == f"rekening …{MAIN[-4:]}"
    assert report.end_balance == Decimal("2282.01")


@pytest.fixture
def mcp(session: Session) -> Iterator[TestClient]:
    value = create_token(session, "claude")
    session.commit()
    with TestClient(create_app(), headers={"Authorization": f"Bearer {value}"}) as c:
        yield c


@pytest.mark.usefixtures("clean_db")
def test_mcp_cashflow_tool(loaded: TestClient, mcp: TestClient) -> None:
    body = mcp.get("/mcp/cashflow-forecast", params={"days": 30}).json()
    assert body["end_balance"] == "7282.01" and body["start_date"] == "2026-11-30"
    assert body["meta"]["period_end"] == "2026-12-30"
    assert [e["amount"] for e in body["upcoming"]] == ["-900.00", "-17.99", "2500.00"]
    assert body["upcoming_total"] == 3
    assert body["weekly_balances"][0]["date"] == "2026-11-30"
    assert body["weekly_balances"][-1] == {"date": "2026-12-30", "balance": "7282.01"}
    assert body["skipped_accounts"] == ["Derde rekening: Geen saldo in de geïmporteerde gegevens."]
    assert "reken niets zelf uit" in body["instructions"]
    assert MAIN not in str(body) and SAVINGS not in str(body) and "BE**" not in str(body)
    assert mcp.get("/mcp/cashflow-forecast", params={"days": 7}).status_code == 422
    # Een sessie (webapp) volstaat niet voor /mcp.
    assert loaded.get("/mcp/cashflow-forecast").status_code == 401


def test_forecast_requires_login(anon_client: TestClient) -> None:
    assert anon_client.get("/forecast/cashflow").status_code == 401


@pytest.mark.usefixtures("clean_db")
def test_empty_database(client: TestClient) -> None:
    r = client.get("/forecast/cashflow").json()
    assert r["start_date"] is None and r["points"] == [] and r["end_balance"] == "0.00"
