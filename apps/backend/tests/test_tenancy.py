"""Sprint 11: meerdere gezinnen (Row Level Security), privé-rekeningen, rollen en uitnodigingen.

Alle gegevens zijn fictief.
"""

import re
from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import ProgrammingError

from app.api.deps import require_user
from app.core.passwords import hash_password
from app.db.session import get_engine, household_session
from app.main import create_app
from app.models import (
    Account,
    Category,
    Household,
    HouseholdMember,
    Transaction,
    User,
    category_templates,
)
from app.services.households import create_household
from app.services.tokens import create_token
from tests.conftest import as_user
from tests.kbc_builder import MAIN, SAVINGS, Row, build
from tests.routes import api_routes

pytestmark = [pytest.mark.db]
MARKER = "GEHEIM-GEZIN-EEN"
PRIVATE_MARKER = "PRIVE-VAN-AN"
PASSWORD = "fictief-wachtwoord-123"  # noqa: S105


def _client(**kwargs) -> TestClient:  # type: ignore[no-untyped-def]
    app = create_app()
    app.dependency_overrides[require_user] = as_user(**kwargs)
    return TestClient(app)


def _upload(c: TestClient, name: str, content: bytes) -> None:
    r = c.post("/imports", files={"file": (name, content, "text/csv")})
    assert r.status_code == 201 and r.json()["status"] == "completed", r.json()


@pytest.fixture
def two_households(clean_db: None) -> Iterator[int]:
    """Gezin 1 en gezin 2 met elk een import van hetzelfde (fictieve) rekeningnummer."""
    with household_session(0) as s:
        second = create_household(s, "Gezin Twee")
        s.commit()
        second_id = second.id
    with _client() as one:
        _upload(
            one,
            "een.csv",
            build(
                [Row(date(2026, 11, 3), "-55,00", MARKER, counterparty="WINKEL EEN")],
                "Rekening Gezin Een",
            ),
        )
    with _client(household_id=second_id) as two:
        _upload(
            two,
            "twee.csv",
            build([Row(date(2026, 11, 4), "-12,00", "TWEEDE GEZIN")], "Rekening Gezin Twee"),
        )
    yield second_id


def test_new_household_gets_default_categories(two_households: int) -> None:
    with household_session(two_households) as s:
        templates = s.scalar(select(func.count()).select_from(category_templates))
        assert templates and s.scalar(select(func.count()).select_from(Category)) == templates
        assert s.scalar(select(func.count()).select_from(Transaction)) == 1


def test_every_get_route_is_isolated(two_households: int) -> None:
    """Gezin 2 vindt via geen enkele GET-route iets van gezin 1 terug."""
    paths = sorted(
        {
            r.path
            for r in api_routes(create_app())
            if "GET" in r.methods
            and "{" not in r.path
            and not r.path.startswith(("/health", "/auth", "/mcp"))
        }
    )
    assert len(paths) >= 20, paths
    with _client(household_id=two_households) as two:
        for path in paths:
            r = two.get(path)
            assert r.status_code < 500, path
            assert MARKER not in r.text and "Gezin Een" not in r.text, path
        accounts = two.get("/accounts").json()
        assert [a["name"] for a in accounts] == ["Rekening Gezin Twee"]
        own = accounts[0]["id"]
        with _client() as one:
            other = one.get("/accounts").json()[0]["id"]
            assert other != own
            # Rechtstreeks een id van gezin 1 opvragen of wijzigen: niet gevonden.
            assert two.patch(f"/accounts/{other}", json={"name": "x"}).status_code == 404
            assert two.get(f"/transactions?account_id={other}").json().get("items", []) == []


def test_mcp_token_is_isolated(two_households: int) -> None:
    with household_session(two_households) as s:
        user = User(
            username="twee",
            password_hash=hash_password(PASSWORD),
            household_id=two_households,
            role="admin",
        )
        s.add(user)
        s.flush()
        value = create_token(s, "claude", user)
        s.commit()
    headers = {"Authorization": f"Bearer {value}"}
    with TestClient(create_app(), headers=headers) as c:
        mcp_paths = {
            r.path
            for r in api_routes(create_app())
            if r.path.startswith("/mcp") and "{" not in r.path
        }
        assert len(mcp_paths) >= 8
        for path in sorted(mcp_paths):
            r = c.get(path)
            assert r.status_code == 200, path
            assert MARKER not in r.text and "Gezin Een" not in r.text, path


def test_row_level_security_in_database(two_households: int) -> None:
    """Zonder gezin ziet de app-rol niets; schrijven naar een ander gezin mislukt."""
    with get_engine().connect() as conn:
        assert conn.scalar(text("SELECT current_user")) == "financeos_app"
        assert conn.scalar(text("SELECT count(*) FROM transactions")) == 0
        conn.execute(text("SELECT set_config('app.household_id', '1', true)"))
        assert conn.scalar(text("SELECT count(*) FROM transactions")) == 1
        with pytest.raises(ProgrammingError):
            conn.execute(
                text(
                    "INSERT INTO categories (name, kind, household_id) VALUES ('x', 'expense', :h)"
                ),
                {"h": two_households},
            )
        conn.rollback()


# --- Privé-rekeningen binnen een gezin -----------------------------------------------------


@pytest.fixture
def private_setup(clean_db: None) -> Iterator[dict[str, int]]:
    """Gezin 1: An heeft een privé-spaarrekening, Bart niet; de zichtrekening is gedeeld."""
    with _client() as admin:
        _upload(admin, "zicht.csv", build([Row(date(2026, 11, 3), "-20,00", "GEDEELD")]))
        _upload(
            admin,
            "spaar.csv",
            build(
                [Row(date(2026, 11, 5), "-300,00", PRIVATE_MARKER, account=SAVINGS)],
                "Spaarrekening An",
            ),
        )
        an = admin.post("/household/members", json={"name": "An"}).json()["members"][0]["id"]
        bart = admin.post("/household/members", json={"name": "Bart"}).json()["members"][1]["id"]
        accounts = {a["name"]: a["id"] for a in admin.get("/accounts").json()}
        savings = accounts["Spaarrekening An"]
        assert admin.patch(f"/accounts/{savings}", json={"owner_member_id": an}).status_code == 200
    with _client(user_id=10, member_id=an) as as_an:
        r = as_an.patch(f"/accounts/{savings}", json={"visibility": "private"})
        assert r.status_code == 200 and r.json()["visibility"] == "private"
    yield {"an": an, "bart": bart, "savings": savings}


def test_private_account_hidden_from_other_member(private_setup: dict[str, int]) -> None:
    with _client(user_id=11, member_id=private_setup["bart"], role="member") as bart:
        assert [a["name"] for a in bart.get("/accounts").json()] == ["Zichtrekening"]
        for path in (
            "/transactions",
            "/summary/monthly?month=2026-11",
            "/data/export/transactions",
        ):
            r = bart.get(path)
            assert r.status_code == 200 and PRIVATE_MARKER not in r.text, path
        assert bart.get("/transactions").json()["total"] == 1
        summary = bart.get("/summary/monthly?month=2026-11").json()
        assert "300" not in str(summary) and "20.00" in str(summary), summary
        categories = bart.get("/summary/categories?month=2026-11")
        assert "300" not in categories.text, categories.text
        # Wel in het gezinsoverzicht, als aggregaat bij An.
        overview = bart.get("/household/overview?month=2026-11").json()
        an = next(g for g in overview["groups"] if g["label"] == "An")
        assert an["expenses"] == "300.00"
        assert PRIVATE_MARKER not in str(overview)
        # Bart kan An's rekening niet zien of wijzigen.
        r = bart.patch(f"/accounts/{private_setup['savings']}", json={"visibility": "shared"})
        assert r.status_code == 404


def test_private_account_visible_to_owner(private_setup: dict[str, int]) -> None:
    with _client(user_id=10, member_id=private_setup["an"], role="member") as an:
        names = sorted(a["name"] for a in an.get("/accounts").json())
        assert names == ["Spaarrekening An", "Zichtrekening"]
        assert PRIVATE_MARKER in an.get("/transactions").text


def test_only_owner_can_make_private(private_setup: dict[str, int]) -> None:
    with _client() as admin:  # beheerder zonder gekoppeld gezinslid
        shared = next(a for a in admin.get("/accounts").json() if a["name"] == "Zichtrekening")
        r = admin.patch(f"/accounts/{shared['id']}", json={"visibility": "private"})
        assert r.status_code == 403
    with _client(user_id=10, member_id=private_setup["an"]) as an:
        # Privé vraagt dat de rekening bij jouw gezinslid hoort.
        r = an.patch(f"/accounts/{shared['id']}", json={"visibility": "private"})
        assert r.status_code == 403
        r = an.patch(
            f"/accounts/{private_setup['savings']}",
            json={"owner_member_id": private_setup["bart"]},
        )
        assert r.status_code == 422


def test_import_keeps_private_account(private_setup: dict[str, int]) -> None:
    """Een beheerder die hetzelfde bestand opnieuw importeert, maakt geen dubbele rekening."""
    with _client() as admin:
        _upload(
            admin,
            "spaar-2.csv",
            build(
                [Row(date(2026, 11, 6), "-1,00", "NOG EEN", account=SAVINGS)], "Spaarrekening An"
            ),
        )
    with household_session(1) as s:
        assert s.scalar(select(func.count()).select_from(Account)) == 2
        assert s.scalar(
            select(Account.visibility).where(Account.id == private_setup["savings"])
        ) == ("private")


# --- Rollen, gebruikers en uitnodigingen ---------------------------------------------------


def _real_admin(anon_client: TestClient) -> None:
    r = anon_client.post("/auth/setup", json={"username": "beheerder", "password": PASSWORD})
    assert r.status_code == 201


@pytest.mark.usefixtures("clean_db")
def test_invitation_flow(anon_client: TestClient) -> None:
    _real_admin(anon_client)
    r = anon_client.post("/users/invitations", json={"role": "member"})
    assert r.status_code == 201
    token = r.json()["token"]
    assert token.startswith("inv_") and r.json()["valid_days"] == 7
    assert len(anon_client.get("/users/invitations").json()) == 1
    admin_cookies = dict(anon_client.cookies)
    anon_client.cookies.clear()

    info = anon_client.get("/auth/invitation", params={"token": token})
    assert info.json() == {"household_name": "Mijn gezin", "role": "member"}
    body = {"token": token, "username": "lid", "password": PASSWORD}
    r = anon_client.post("/auth/accept-invitation", json=body)
    assert r.status_code == 201 and r.json()["role"] == "member"
    # Eenmalig.
    anon_client.cookies.clear()
    again = {**body, "username": "lid2"}
    assert anon_client.post("/auth/accept-invitation", json=again).status_code == 404
    assert (
        anon_client.get("/auth/invitation", params={"token": "inv_onbekend123"}).status_code == 404
    )

    # Een lid mag geen beheeracties doen.
    assert anon_client.post(
        "/auth/login", json={"username": "lid", "password": PASSWORD}
    ).is_success
    assert anon_client.post("/users/invitations", json={}).status_code == 403
    assert (
        anon_client.post("/data/wipe", json={"password": PASSWORD, "confirm": "WIS"}).status_code
        == 403
    )
    assert anon_client.post("/household/members", json={"name": "X"}).status_code == 403
    users = anon_client.get("/users").json()
    assert sorted(u["username"] for u in users) == ["beheerder", "lid"]

    anon_client.cookies.clear()
    anon_client.cookies.update(admin_cookies)
    lid = next(u for u in users if u["username"] == "lid")
    me = next(u for u in users if u["username"] == "beheerder")
    # Laatste beheerder blijft beheerder; zichzelf verwijderen kan niet.
    assert anon_client.patch(f"/users/{me['id']}", json={"role": "member"}).status_code == 422
    assert anon_client.delete(f"/users/{me['id']}").status_code == 422
    assert (
        anon_client.patch(f"/users/{lid['id']}", json={"role": "admin"}).json()["role"] == "admin"
    )
    assert anon_client.delete(f"/users/{lid['id']}").status_code == 204
    assert [u["username"] for u in anon_client.get("/users").json()] == ["beheerder"]


@pytest.mark.usefixtures("clean_db")
def test_link_user_to_member(anon_client: TestClient) -> None:
    _real_admin(anon_client)
    member = anon_client.post("/household/members", json={"name": "An"}).json()["members"][0]
    me = anon_client.get("/users").json()[0]
    r = anon_client.patch(f"/users/{me['id']}", json={"member_id": member["id"]})
    assert r.status_code == 200 and r.json()["member_id"] == member["id"]
    assert anon_client.get("/auth/status").json()["member_id"] == member["id"]
    r = anon_client.patch(f"/users/{me['id']}", json={"unlink_member": True})
    assert r.json()["member_id"] is None
    assert anon_client.patch(f"/users/{me['id']}", json={"member_id": 9999}).status_code == 422


def test_users_of_other_household_not_reachable(two_households: int) -> None:
    with household_session(two_households) as s:
        other = User(
            username="ander",
            password_hash=hash_password(PASSWORD),
            household_id=two_households,
            role="admin",
        )
        s.add(other)
        s.commit()
        other_id = other.id
    with _client() as one:
        assert all(u["username"] != "ander" for u in one.get("/users").json())
        assert one.patch(f"/users/{other_id}", json={"role": "member"}).status_code == 422
        assert one.delete(f"/users/{other_id}").status_code == 422


def test_cli_create_household(clean_db: None, monkeypatch: pytest.MonkeyPatch) -> None:
    from app import cli

    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: PASSWORD)
    assert cli.main(["create-household", "Gezin Drie", "drie"]) == 0
    assert cli.main(["create-household", "Gezin Vier", "drie"]) == 1  # naam bezet
    with household_session(0) as s:
        household = s.scalar(select(Household).where(Household.name == "Gezin Drie"))
        assert household is not None
        user = s.scalar(select(User).where(User.username == "drie"))
        assert user is not None and user.household_id == household.id and user.role == "admin"
    with household_session(household.id) as s:
        assert s.scalar(select(func.count()).select_from(Category)) > 0
        assert s.scalar(select(func.count()).select_from(HouseholdMember)) == 0


def test_masked_iban_only(two_households: int) -> None:
    with _client(household_id=two_households) as two:
        text_ = two.get("/accounts").text
        assert MAIN not in text_ and not re.search(r"BE\d{14}", text_)


@pytest.mark.usefixtures("clean_db")
def test_every_tenant_table_has_forced_rls() -> None:
    """Elke tabel met household_id (behalve de aanmeldtabellen) staat onder FORCE RLS."""
    from app.db.session import get_admin_engine

    unscoped = {"users", "api_tokens", "invitations"}
    with get_admin_engine().connect() as conn:
        rows = conn.execute(
            text(
                "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity, "
                "EXISTS (SELECT 1 FROM pg_policies p WHERE p.tablename = c.relname "
                "AND p.policyname = 'tenant_isolation') "
                "FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid "
                "WHERE a.attname = 'household_id' AND c.relkind = 'r' "
                "AND c.relnamespace = 'public'::regnamespace"
            )
        ).all()
    tenant = [r for r in rows if r[0] not in unscoped]
    assert len(tenant) >= 17
    assert [r[0] for r in tenant if not (r[1] and r[2] and r[3])] == []
