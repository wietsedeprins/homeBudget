"""Gezinsanalyse (Sprint 8). Alle data en rekeningnummers zijn fictief.

Gezin: An (zichtrekening MAIN in FinanceOS) en Bram (rekening bij een andere bank, niet
geïmporteerd; enkel het nummer is opgegeven). Gezamenlijke rekening: SAVINGS (soort joint).
Per maand (oktober en november 2026):
- An: loon + € 3.000, boodschappen - € 100, overschrijving - € 800 naar de gezamenlijke rekening;
- gezamenlijk: + € 800 van An, + € 600 van Bram, huur - € 1.000, boodschappen - € 400.
"""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import create_app
from app.models import AuditLog, HouseholdMemberIban
from app.services.tokens import create_token
from tests.kbc_builder import EMPLOYER, LANDLORD, MAIN, SAVINGS, Row, build

pytestmark = [pytest.mark.db]
BRAM = "BE21001234567803"  # fictief, geldig controlegetal


def rows_main() -> list[Row]:
    rows = []
    for month in (10, 11):
        rows += [
            Row(date(2026, month, 25), "3.000,00", "LOON", counterparty_iban=EMPLOYER),
            Row(date(2026, month, 12), "-100,00", "DELHAIZE"),
            Row(date(2026, month, 26), "-800,00", "NAAR GEZAMENLIJK", counterparty_iban=SAVINGS),
        ]
    return rows


def rows_joint() -> list[Row]:
    rows = []
    for month in (10, 11):
        rows += [
            Row(date(2026, month, 26), "800,00", "VAN AN", counterparty_iban=MAIN, account=SAVINGS),
            Row(
                date(2026, month, 27), "600,00", "BIJDRAGE", counterparty_iban=BRAM, account=SAVINGS
            ),
            Row(
                date(2026, month, 2),
                "-1.000,00",
                "HUUR",
                counterparty_iban=LANDLORD,
                account=SAVINGS,
            ),
            Row(date(2026, month, 14), "-400,00", "COLRUYT", account=SAVINGS),
        ]
    return rows


@pytest.fixture
def family(client: TestClient) -> dict[str, int]:
    for name, content in (
        ("zicht.csv", build(rows_main())),
        ("samen.csv", build(rows_joint(), account_name="Gezamenlijke rekening")),
    ):
        r = client.post("/imports", files={"file": (name, content, "text/csv")})
        assert r.status_code == 201 and r.json()["status"] == "completed", r.json()
    accounts = {a["name"]: a["id"] for a in client.get("/accounts").json()}
    an = client.post("/household/members", json={"name": " An ", "split_percent": "60"})
    assert an.status_code == 201
    bram = client.post("/household/members", json={"name": "Bram", "split_percent": "40"}).json()
    ids = {m["name"]: m["id"] for m in bram["members"]}
    client.patch(f"/accounts/{accounts['Zichtrekening']}", json={"owner_member_id": ids["An"]})
    client.patch(f"/accounts/{accounts['Gezamenlijke rekening']}", json={"kind": "joint"})
    r = client.post(f"/household/members/{ids['Bram']}/ibans", json={"iban": "be21 0012 3456 7803"})
    assert r.status_code == 201
    return {**ids, **accounts}


@pytest.mark.usefixtures("clean_db")
def test_members_and_ibans(client: TestClient, family: dict[str, int], session: Session) -> None:
    household = client.get("/household").json()
    assert household["split_mode"] == "equal"
    an, bram = household["members"]
    assert an == {
        "id": family["An"],
        "name": "An",
        "split_percent": "60.00",
        "account_ids": [family["Zichtrekening"]],
        "ibans": [],
    }
    assert bram["ibans"][0]["iban_masked"] == "BE** **** **** 7803"
    stored = session.scalars(select(HouseholdMemberIban)).one()
    assert BRAM not in (stored.iban_hmac, stored.iban_masked)
    assert session.scalars(select(AuditLog).where(AuditLog.action == "member_iban_added")).one()

    bad = client.post(f"/household/members/{family['Bram']}/ibans", json={"iban": BRAM[:-1] + "4"})
    assert bad.status_code == 422
    dup = client.post(f"/household/members/{family['An']}/ibans", json={"iban": BRAM})
    assert dup.status_code == 409
    own = client.post(f"/household/members/{family['An']}/ibans", json={"iban": MAIN})
    assert own.status_code == 409 and "Rekeningen" in own.json()["detail"]
    assert client.post("/household/members", json={"name": "An"}).status_code == 409
    assert (
        client.post("/household/members", json={"name": "X", "split_percent": "101"}).status_code
        == 422
    )
    r = client.patch(f"/accounts/{family['Zichtrekening']}", json={"owner_member_id": 999})
    assert r.status_code == 422


@pytest.mark.usefixtures("clean_db")
def test_overview_per_person(client: TestClient, family: dict[str, int]) -> None:
    r = client.get("/household/overview", params={"month": "2026-11"}).json()
    assert r["month"] == "2026-11-01" and r["member_count"] == 2
    groups = {g["key"]: g for g in r["groups"]}
    assert list(groups) == [f"member:{family['An']}", f"member:{family['Bram']}", "joint"]
    an = groups[f"member:{family['An']}"]
    # De overschrijving naar de gezamenlijke rekening is intern: geen uitgave.
    assert (an["income"], an["expenses"], an["net"]) == ("3000.00", "100.00", "2900.00")
    assert groups[f"member:{family['Bram']}"]["account_count"] == 0
    joint = groups["joint"]
    # De bijdrage van Bram komt van buiten FinanceOS: inkomen voor de gezamenlijke rekening.
    assert (joint["income"], joint["expenses"]) == ("600.00", "1400.00")
    assert joint["top_categories"][0]["amount"] == "1000.00"
    total = r["total"]
    assert (total["income"], total["expenses"], total["net"]) == ("3600.00", "1500.00", "2100.00")
    assert total["account_count"] == 2 and r["method"]


@pytest.mark.usefixtures("clean_db")
def test_categories_trend(client: TestClient, family: dict[str, int]) -> None:
    r = client.get("/household/categories").json()
    assert r["months"] == ["2026-10-01", "2026-11-01"]
    assert r["monthly_totals"] == ["1500.00", "1500.00"] and r["total"] == "3000.00"
    top = r["categories"][0]
    assert top["monthly"] == ["1000.00", "1000.00"] and top["average"] == "1000.00"
    assert top["by_group"] == {
        f"member:{family['An']}": "0.00",
        f"member:{family['Bram']}": "0.00",
        "joint": "2000.00",
    }
    assert sum(len(c["monthly"]) for c in r["categories"]) == 2 * len(r["categories"])
    assert [g["label"] for g in r["groups"]] == ["An", "Bram", "Gezamenlijk"]


@pytest.mark.usefixtures("clean_db")
def test_split_equal_fixed_and_income(client: TestClient, family: dict[str, int]) -> None:
    equal = client.get("/household/split").json()
    assert equal["mode"] == "equal" and equal["joint_account_count"] == 1
    nov = equal["months"][-1]
    assert nov["month"] == "2026-11-01" and nov["joint_expenses"] == "1400.00"
    an, bram = nov["members"]
    assert (an["contributed"], an["expected"], an["difference"]) == ("800.00", "700.00", "100.00")
    assert (bram["contributed"], bram["expected"], bram["difference"]) == (
        "600.00",
        "700.00",
        "-100.00",
    )
    assert nov["other_deposits"] == "0.00"
    total_an, total_bram = equal["totals"]
    assert (total_an["contributed"], total_an["difference"]) == ("1600.00", "200.00")
    assert total_bram["share_percent"] == "50.00" and equal["joint_expenses"] == "2800.00"

    client.patch("/household/settings", json={"split_mode": "fixed"})
    fixed = client.get("/household/split", params={"month": "2026-11", "months": 1}).json()
    (month,) = fixed["months"]
    an, bram = month["members"]
    assert (an["expected"], an["difference"]) == ("840.00", "-40.00")
    assert (bram["expected"], bram["difference"]) == ("560.00", "40.00")
    assert fixed["notes"] == []

    client.patch(f"/household/members/{family['Bram']}", json={"split_percent": "30"})
    broken = client.get("/household/split", params={"months": 1}).json()
    assert broken["months"][0]["mode_used"] == "equal"
    assert "geen 100 %" in broken["notes"][0]

    client.patch("/household/settings", json={"split_mode": "income"})
    income = client.get("/household/split", params={"months": 1}).json()
    assert income["mode_label"] == "Naar inkomen"
    assert "Geen inkomen gevonden voor Bram." in income["notes"][0]
    two = client.get("/household/split", params={"months": 2}).json()["notes"]
    assert two == [
        "2 maanden (oktober 2026 – november 2026): Geen inkomen gevonden voor Bram. "
        "Daar gelijk verdeeld."
    ]


@pytest.mark.usefixtures("clean_db")
def test_unknown_deposits_and_deleting_member(client: TestClient, family: dict[str, int]) -> None:
    ibans = client.get("/household").json()["members"][1]["ibans"]
    client.delete(f"/household/members/{family['Bram']}/ibans/{ibans[0]['id']}")
    nov = client.get("/household/split").json()["months"][-1]
    assert nov["other_deposits"] == "600.00" and nov["members"][1]["contributed"] == "0.00"

    left = client.delete(f"/household/members/{family['An']}").json()
    assert [m["name"] for m in left["members"]] == ["Bram"]
    account = next(a for a in client.get("/accounts").json() if a["id"] == family["Zichtrekening"])
    assert account["owner_member_id"] is None  # rekening blijft, niet meer toegewezen
    groups = client.get("/household/overview").json()["groups"]
    assert [g["key"] for g in groups][-1] == "unassigned"


@pytest.mark.usefixtures("clean_db")
def test_empty_states(client: TestClient) -> None:
    split = client.get("/household/split").json()
    assert split["notes"] == ["Voeg eerst gezinsleden toe."] and split["months"] == []
    assert client.get("/household/overview").json()["total"] is None
    assert client.get("/household/categories").json()["categories"] == []
    client.post("/household/members", json={"name": "An"})
    assert "Geen gezamenlijke rekening" in client.get("/household/split").json()["notes"][0]


@pytest.fixture
def mcp(session: Session) -> Iterator[TestClient]:
    value = create_token(session, "claude")
    session.commit()
    with TestClient(create_app(), headers={"Authorization": f"Bearer {value}"}) as c:
        yield c


def test_household_routes_require_login(anon_client: TestClient) -> None:
    for path in ("/household", "/household/overview", "/household/split"):
        assert anon_client.get(path).status_code == 401


@pytest.mark.usefixtures("clean_db")
def test_mcp_household_summary(family: dict[str, int], mcp: TestClient) -> None:
    body = mcp.get("/mcp/household", params={"month": "2026-11", "months": 2}).json()
    assert body["month"] == "2026-11-01" and body["member_count"] == 2
    assert [g["group"] for g in body["groups"]] == ["An", "Bram", "Gezamenlijk"]
    assert body["split_mode"] == "Gelijk verdeeld" and body["split_months"] == 2
    assert body["joint_expenses"] == "2800.00"
    an, bram = body["split_totals"]
    assert (an["member"], an["difference"]) == ("An", "200.00")
    assert (bram["member"], bram["difference"]) == ("Bram", "-200.00")
    assert body["meta"]["period_start"] == "2026-10-01"
    assert body["meta"]["period_end"] == "2026-11-30"
    text = str(body)
    assert BRAM not in text and "7803" not in text  # geen rekeningnummers richting Claude
    assert mcp.get("/mcp/household", params={"months": 30}).status_code == 422
