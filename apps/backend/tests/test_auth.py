"""Authenticatie van de webinterface."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import SESSION_COOKIE, require_mcp_token, require_user
from app.cli import main as cli_main
from app.core.passwords import hash_password, token_hash, verify_password
from app.main import create_app
from app.models import AuditLog, User, UserSession
from tests.routes import api_routes

PASSWORD = "correct-horse-battery"
CREDS = {"username": "wietse", "password": PASSWORD}


def test_password_hash_roundtrip() -> None:
    stored = hash_password(PASSWORD)
    assert stored.startswith("scrypt$") and PASSWORD not in stored
    assert verify_password(PASSWORD, stored)
    assert not verify_password("fout-wachtwoord-123", stored)
    assert not verify_password(PASSWORD, "kapot")
    assert hash_password(PASSWORD) != stored  # willekeurig zout


def test_all_data_routes_require_login() -> None:
    routes = list(api_routes(create_app()))
    assert len(routes) >= 40, "routes niet gevonden: de controle zou niets testen"
    for route in routes:
        if route.path.startswith(("/health", "/auth", "/public")):
            continue
        if route.path == "/billing/webhook/mollie":  # Mollie; status via de API opgevraagd
            assert route.methods == {"POST"}
            continue
        if route.path.startswith("/mcp"):
            assert require_mcp_token in route.dependency_calls, route.path
            assert route.methods == {"GET"}, route.path
            continue
        assert require_user in route.dependency_calls, route.path


@pytest.mark.db
@pytest.mark.usefixtures("clean_db")
class TestAuthFlow:
    def test_requests_without_session_are_rejected(self, anon_client: TestClient) -> None:
        for path in ("/accounts", "/transactions", "/summary/monthly", "/categories"):
            assert anon_client.get(path).status_code == 401
        assert anon_client.get("/health").status_code == 200

    def test_setup_then_login_logout(self, anon_client: TestClient, session: Session) -> None:
        status = anon_client.get("/auth/status").json()
        assert status["setup_required"] is True and status["authenticated"] is False
        assert status["username"] is None and status["household_name"] is None
        r = anon_client.post("/auth/setup", json=CREDS)
        assert r.status_code == 201
        cookie = r.headers["set-cookie"]
        assert "HttpOnly" in cookie and "SameSite=strict" in cookie
        assert anon_client.get("/accounts").status_code == 200
        me = anon_client.get("/auth/status").json()
        assert me["username"] == "wietse" and me["role"] == "admin"
        assert me["household_name"] == "Mijn gezin"

        # Tweede setup kan niet meer.
        assert anon_client.post("/auth/setup", json=CREDS).status_code == 409

        # Token staat enkel gehasht in de database.
        token = anon_client.cookies[SESSION_COOKIE]
        stored = session.scalars(select(UserSession.token_hash)).all()
        assert token not in stored and token_hash(token) in stored
        assert PASSWORD not in session.scalar(select(User.password_hash))

        assert anon_client.post("/auth/logout").status_code == 204
        anon_client.cookies.clear()
        assert anon_client.get("/accounts").status_code == 401
        assert session.scalar(select(func.count()).select_from(UserSession)) == 0

        assert anon_client.post("/auth/login", json=CREDS).status_code == 200
        assert anon_client.get("/accounts").status_code == 200

    def test_weak_password_refused(self, anon_client: TestClient) -> None:
        r = anon_client.post("/auth/setup", json={"username": "a", "password": "kort"})
        assert r.status_code == 422
        assert anon_client.get("/auth/status").json()["setup_required"] is True

    def test_wrong_password_and_lockout(self, anon_client: TestClient) -> None:
        anon_client.post("/auth/setup", json=CREDS)
        anon_client.cookies.clear()
        wrong = {"username": "wietse", "password": "verkeerd-wachtwoord"}
        for _ in range(5):
            r = anon_client.post("/auth/login", json=wrong)
            assert r.status_code == 401
            assert r.json()["detail"] == "Gebruikersnaam of wachtwoord onjuist."
        assert anon_client.post("/auth/login", json=CREDS).status_code == 429
        unknown = {"username": "onbekend", "password": PASSWORD}
        assert anon_client.post("/auth/login", json=unknown).status_code == 401

    def test_invalid_or_expired_token(self, anon_client: TestClient, session: Session) -> None:
        anon_client.post("/auth/setup", json=CREDS)
        session.execute(UserSession.__table__.update().values(expires_at=func.now()))
        session.commit()
        assert anon_client.get("/accounts").status_code == 401
        anon_client.cookies.set(SESSION_COOKIE, "verzonnen-token")
        assert anon_client.get("/accounts").status_code == 401

    def test_foreign_origin_is_rejected(self, anon_client: TestClient) -> None:
        r = anon_client.post("/auth/setup", json=CREDS, headers={"Origin": "https://evil.example"})
        assert r.status_code == 403
        ok = anon_client.post(
            "/auth/setup", json=CREDS, headers={"Origin": "http://127.0.0.1:3000"}
        )
        assert ok.status_code == 201

    def test_cli_set_password(
        self, anon_client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr("getpass.getpass", lambda prompt="": PASSWORD)
        assert cli_main(["set-password", "wietse"]) == 0
        assert anon_client.post("/auth/login", json=CREDS).status_code == 200

        new = "een-heel-nieuw-wachtwoord"
        monkeypatch.setattr("getpass.getpass", lambda prompt="": new)
        assert cli_main(["set-password", "wietse"]) == 0
        # Bestaande sessie is afgemeld, oud wachtwoord werkt niet meer.
        assert anon_client.get("/accounts").status_code == 401
        assert anon_client.post("/auth/login", json=CREDS).status_code == 401
        assert anon_client.post("/auth/login", json={**CREDS, "password": new}).status_code == 200
        actions = session.scalars(select(AuditLog.action)).all()
        assert actions == ["user_created", "password_changed"]

        monkeypatch.setattr("getpass.getpass", lambda prompt="": "kort")
        assert cli_main(["set-password", "wietse"]) == 1
