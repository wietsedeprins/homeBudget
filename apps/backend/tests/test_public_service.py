"""Sprint 12: registratie, e-mailverificatie, wachtwoordherstel, tweestapsverificatie,
abonnementen (Mollie gesimuleerd), limieten en alleen-lezen. Enkel fictieve gegevens."""

import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import totp
from app.core.config import get_settings
from app.db.session import household_session
from app.main import create_app
from app.models import BillingEvent, Subscription, User
from app.services import mailer
from app.services.billing import _period_end, account_limit_error, billing_state
from app.services.mollie import MollieClient, set_mollie

PASSWORD = "een-lang-fictief-wachtwoord"


@pytest.fixture
def public(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("FINANCEOS_PUBLIC", "true")
    monkeypatch.setenv("FINANCEOS_MAIL_BACKEND", "memory")
    monkeypatch.setenv("FINANCEOS_BILLING", "true")
    monkeypatch.setenv("FINANCEOS_PUBLIC_URL", "https://financeos.example")
    get_settings.cache_clear()
    mailer.OUTBOX.clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()
    mailer.OUTBOX.clear()


def _link_token(kind: str) -> str:
    body = mailer.OUTBOX[-1].body
    match = re.search(rf"{kind}\?token=(\S+)", body)
    assert match, body
    return match.group(1)


def _register(anon: TestClient, name: str = "jan", email: str = "jan@example.test") -> None:
    res = anon.post(
        "/auth/register",
        json={
            "household_name": f"Gezin {name}",
            "username": name,
            "email": email,
            "password": PASSWORD,
            "accept_terms": True,
        },
    )
    assert res.status_code == 201, res.text


def _verified(anon: TestClient, name: str = "jan", email: str = "jan@example.test") -> None:
    _register(anon, name, email)
    res = anon.post("/auth/verify-email", json={"token": _link_token("e-mail-bevestigen")})
    assert res.is_success


def _login(anon: TestClient, username: str = "jan") -> dict[str, Any]:
    res = anon.post("/auth/login", json={"username": username, "password": PASSWORD})
    assert res.status_code == 200, res.text
    return res.json()


# --- TOTP (zonder database) ----------------------------------------------------------------


def test_totp_rfc6238_vector() -> None:
    # Testvector uit RFC 6238 (SHA-1, geheim "12345678901234567890"), laatste 6 cijfers.
    import base64

    secret = base64.b32encode(b"12345678901234567890").decode()
    assert totp.code_at(secret, 59) == "287082"
    assert totp.code_at(secret, 1111111109) == "081804"


def test_totp_verify_window_and_reuse() -> None:
    secret = totp.new_secret()
    now = 1_800_000_000.0
    code = totp.code_at(secret, now)
    step = totp.verify(secret, code, None, now)
    assert step is not None
    assert totp.verify(secret, code, step, now) is None  # zelfde code niet opnieuw
    assert totp.verify(secret, totp.code_at(secret, now - 30), None, now) is not None
    assert totp.verify(secret, totp.code_at(secret, now - 90), None, now) is None
    assert totp.verify(secret, "abcdef", None, now) is None


def test_totp_secret_encrypted() -> None:
    secret = totp.new_secret()
    stored = totp.encrypt_secret(secret)
    assert secret not in stored
    assert totp.decrypt_secret(stored) == secret


def test_period_end_clamps_to_month_end() -> None:
    assert _period_end(datetime(2027, 1, 31, 12, tzinfo=UTC)) == datetime(2027, 2, 28, tzinfo=UTC)
    assert _period_end(datetime(2026, 12, 15, tzinfo=UTC)) == datetime(2027, 1, 15, tzinfo=UTC)


# --- Registratie ---------------------------------------------------------------------------


@pytest.mark.db
def test_register_closed_without_public_mode(clean_db: None, anon_client: TestClient) -> None:
    res = anon_client.post(
        "/auth/register",
        json={
            "household_name": "x",
            "username": "jan",
            "email": "jan@example.test",
            "password": PASSWORD,
            "accept_terms": True,
        },
    )
    assert res.status_code == 404
    assert anon_client.get("/public/info").json()["registration_open"] is False


@pytest.mark.db
def test_register_verify_and_login(clean_db: None, public: None, anon_client: TestClient) -> None:
    info = anon_client.get("/public/info").json()
    assert info["registration_open"] and [p["code"] for p in info["plans"]] == ["basis", "plus"]

    _register(anon_client)
    assert mailer.OUTBOX[-1].to == "jan@example.test"
    # Niet aanmelden zonder bevestiging.
    res = anon_client.post("/auth/login", json={"username": "jan", "password": PASSWORD})
    assert res.status_code == 403
    assert anon_client.post(
        "/auth/verify-email", json={"token": _link_token("e-mail-bevestigen")}
    ).is_success
    status = _login(anon_client, "jan@example.test")  # ook met e-mailadres
    assert status["authenticated"] and status["role"] == "admin"
    assert status["household_name"] == "Gezin jan"
    assert status["two_factor_setup_required"] is True
    # Proefperiode van 30 dagen.
    billing = anon_client.get("/billing").json()
    assert billing["status"] == "trialing" and billing["plan"]["code"] == "trial"
    # Beheeracties vragen tweestapsverificatie in de publieke modus.
    assert anon_client.post("/users/invitations", json={"role": "member"}).status_code == 403


@pytest.mark.db
def test_register_does_not_reveal_existing_email(
    clean_db: None, public: None, anon_client: TestClient
) -> None:
    _register(anon_client)
    sent = len(mailer.OUTBOX)
    _register(anon_client, "piet", "JAN@example.test")  # zelfde adres: neutraal antwoord
    assert len(mailer.OUTBOX) == sent
    with household_session(1) as s:
        assert s.scalar(select(User).where(User.username == "piet")) is None


@pytest.mark.db
def test_register_requires_terms_and_strong_password(
    clean_db: None, public: None, anon_client: TestClient
) -> None:
    body = {
        "household_name": "x",
        "username": "jan",
        "email": "jan@example.test",
        "password": PASSWORD,
        "accept_terms": False,
    }
    assert anon_client.post("/auth/register", json=body).status_code == 422
    body |= {"accept_terms": True, "password": "kort"}
    assert anon_client.post("/auth/register", json=body).status_code == 422
    body |= {"password": PASSWORD, "email": "geen-adres"}
    assert anon_client.post("/auth/register", json=body).status_code == 422


@pytest.mark.db
def test_verification_token_single_use(
    clean_db: None, public: None, anon_client: TestClient
) -> None:
    _register(anon_client)
    token = _link_token("e-mail-bevestigen")
    assert anon_client.post("/auth/verify-email", json={"token": token}).is_success
    assert anon_client.post("/auth/verify-email", json={"token": token}).status_code == 404
    assert (
        anon_client.post("/auth/verify-email", json={"token": "ver_" + "x" * 40}).status_code == 404
    )


@pytest.mark.db
def test_forgot_and_reset_password(clean_db: None, public: None, anon_client: TestClient) -> None:
    _verified(anon_client)
    _login(anon_client)
    # Onbekend adres: zelfde antwoord, geen mail.
    sent = len(mailer.OUTBOX)
    res = anon_client.post("/auth/forgot-password", json={"email": "onbekend@example.test"})
    assert res.is_success and len(mailer.OUTBOX) == sent
    assert anon_client.post("/auth/forgot-password", json={"email": "jan@example.test"}).is_success
    token = _link_token("wachtwoord-herstellen")
    new = "nog-een-ander-lang-wachtwoord"
    res = anon_client.post("/auth/reset-password", json={"token": token, "password": new})
    assert res.is_success
    # Bestaande sessie vervalt; oude wachtwoord werkt niet meer.
    assert anon_client.get("/auth/status").json()["authenticated"] is False
    bad = anon_client.post("/auth/login", json={"username": "jan", "password": PASSWORD})
    assert bad.status_code == 401
    assert anon_client.post("/auth/login", json={"username": "jan", "password": new}).is_success
    again = anon_client.post("/auth/reset-password", json={"token": token, "password": new})
    assert again.status_code == 404


@pytest.mark.db
def test_reset_token_expires(clean_db: None, public: None, anon_client: TestClient) -> None:
    from app.models import AuthToken

    _verified(anon_client)
    anon_client.post("/auth/forgot-password", json={"email": "jan@example.test"})
    token = _link_token("wachtwoord-herstellen")
    with household_session(1) as s:
        s.execute(update(AuthToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
        s.commit()
    res = anon_client.post("/auth/reset-password", json={"token": token, "password": PASSWORD})
    assert res.status_code == 404


# --- Tweestapsverificatie ------------------------------------------------------------------


def _enable_2fa(anon: TestClient) -> tuple[str, list[str]]:
    setup = anon.post("/account/2fa/setup", json={"password": PASSWORD})
    assert setup.is_success, setup.text
    secret = setup.json()["secret"]
    assert setup.json()["otpauth_uri"].startswith("otpauth://totp/FinanceOS")
    wrong = anon.post("/account/2fa/enable", json={"code": "000000"})
    if totp.code_at(secret) != "000000":
        assert wrong.status_code == 422
    res = anon.post("/account/2fa/enable", json={"code": totp.code_at(secret)})
    assert res.is_success, res.text
    return secret, res.json()["recovery_codes"]


@pytest.mark.db
def test_two_factor_login_flow(clean_db: None, public: None, anon_client: TestClient) -> None:
    _verified(anon_client)
    _login(anon_client)
    secret, codes = _enable_2fa(anon_client)
    assert len(codes) == 10
    with household_session(1) as s:
        user = s.scalar(select(User).where(User.username == "jan"))
        assert user is not None and secret not in (user.totp_secret or "")
        assert codes[0] not in (user.recovery_codes or [])  # enkel hashes
    assert anon_client.get("/auth/status").json()["two_factor_setup_required"] is False
    anon_client.post("/auth/logout")

    first = _login(anon_client)
    assert first["authenticated"] is False and first["two_factor_pending"] is True
    assert "financeos_session" not in anon_client.cookies
    assert anon_client.get("/billing").status_code == 401
    challenge = first["challenge"]
    bad = anon_client.post("/auth/login/totp", json={"challenge": challenge, "code": "12345678"})
    assert bad.status_code == 401
    # Huidige code is al gebruikt bij het inschakelen (zelfde tijdstap): herstelcode gebruiken.
    ok = anon_client.post("/auth/login/totp", json={"challenge": challenge, "code": codes[0]})
    assert ok.status_code == 200 and ok.json()["authenticated"] is True
    assert anon_client.get("/account").json()["recovery_codes_left"] == 9
    # Challenge is eenmalig; herstelcode ook.
    anon_client.post("/auth/logout")
    again = _login(anon_client)["challenge"]
    used = anon_client.post("/auth/login/totp", json={"challenge": again, "code": codes[0]})
    assert used.status_code == 401
    reuse = anon_client.post("/auth/login/totp", json={"challenge": challenge, "code": codes[1]})
    assert reuse.status_code == 401


@pytest.mark.db
def test_two_factor_challenge_attempt_limit(
    clean_db: None, public: None, anon_client: TestClient
) -> None:
    _verified(anon_client)
    _login(anon_client)
    _, codes = _enable_2fa(anon_client)
    anon_client.post("/auth/logout")
    challenge = _login(anon_client)["challenge"]
    for _ in range(5):
        anon_client.post("/auth/login/totp", json={"challenge": challenge, "code": "zzzz-zzzz"})
    res = anon_client.post("/auth/login/totp", json={"challenge": challenge, "code": codes[2]})
    assert res.status_code == 401


@pytest.mark.db
def test_disable_two_factor_needs_password_and_code(
    clean_db: None, public: None, anon_client: TestClient
) -> None:
    _verified(anon_client)
    _login(anon_client)
    secret, _ = _enable_2fa(anon_client)
    res = anon_client.post(
        "/account/2fa/disable", json={"password": "fout-wachtwoord", "code": "123456"}
    )
    assert res.status_code == 403
    with household_session(1) as s:  # volgende tijdstap toelaten
        s.execute(update(User).values(totp_last_step=totp.current_step() - 2))
        s.commit()
    res = anon_client.post(
        "/account/2fa/disable", json={"password": PASSWORD, "code": totp.code_at(secret)}
    )
    assert res.is_success and res.json()["two_factor_enabled"] is False


@pytest.mark.db
def test_change_email_requires_verification(
    clean_db: None, public: None, anon_client: TestClient
) -> None:
    _verified(anon_client)
    _login(anon_client)
    res = anon_client.post(
        "/account/email", json={"email": "nieuw@example.test", "password": PASSWORD}
    )
    assert res.is_success and res.json()["email_verified"] is False
    assert mailer.OUTBOX[-1].to == "nieuw@example.test"


# --- Abonnementen --------------------------------------------------------------------------


class FakeMollie(MollieClient):
    def __init__(self) -> None:
        super().__init__("test_fictief", "https://mollie.invalid")
        self.payments: dict[str, dict[str, Any]] = {}
        self.calls: list[tuple[str, str]] = []

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        self.calls.append((method, path))
        if path == "/customers":
            return {"id": "cst_fictief1"}
        if path == "/payments":
            self.payments["tr_first1"] = {
                "id": "tr_first1",
                "status": "open",
                "sequenceType": "first",
                "customerId": "cst_fictief1",
                "metadata": body["metadata"],  # type: ignore[index]
                "amount": body["amount"],  # type: ignore[index]
                "_links": {"checkout": {"href": "https://mollie.invalid/checkout/1"}},
            }
            return self.payments["tr_first1"]
        if path.startswith("/payments/"):
            return self.payments[path.rsplit("/", 1)[1]]
        if path.endswith("/subscriptions"):
            return {"id": "sub_fictief1"}
        return None


@pytest.fixture
def mollie() -> Iterator[FakeMollie]:
    fake = FakeMollie()
    set_mollie(fake)
    yield fake
    set_mollie(None)


def _admin_with_2fa(anon: TestClient) -> None:
    _verified(anon)
    _login(anon)
    _enable_2fa(anon)


@pytest.mark.db
def test_checkout_and_webhook_activate_plan(
    clean_db: None, public: None, anon_client: TestClient, mollie: FakeMollie
) -> None:
    _admin_with_2fa(anon_client)
    res = anon_client.post("/billing/checkout", json={"plan": "basis"})
    assert res.is_success, res.text
    assert res.json()["checkout_url"] == "https://mollie.invalid/checkout/1"
    assert mollie.payments["tr_first1"]["amount"] == {"currency": "EUR", "value": "3.00"}

    # Webhook vóór betaling: niets verandert.
    hook = anon_client.post("/billing/webhook/mollie", data={"id": "tr_first1"})
    assert hook.status_code == 200
    assert anon_client.get("/billing").json()["status"] == "trialing"

    mollie.payments["tr_first1"]["status"] = "paid"
    assert anon_client.post("/billing/webhook/mollie", data={"id": "tr_first1"}).status_code == 200
    assert anon_client.post("/billing/webhook/mollie", data={"id": "tr_first1"}).status_code == 200
    billing = anon_client.get("/billing").json()
    assert billing["status"] == "active" and billing["plan"]["code"] == "basis"
    assert ("POST", "/customers/cst_fictief1/subscriptions") in mollie.calls
    with household_session(2) as s:
        events = s.scalars(select(BillingEvent)).all()
        assert [(e.status, e.amount) for e in events] == [
            ("open", Decimal("3.00")),
            ("paid", Decimal("3.00")),
        ]
        assert s.scalar(select(Subscription)).mollie_subscription_id == "sub_fictief1"  # type: ignore[union-attr]

    # Terugkerende betaling mislukt -> achterstallig, nog geen alleen-lezen.
    mollie.payments["tr_rec1"] = {
        "id": "tr_rec1",
        "status": "failed",
        "subscriptionId": "sub_fictief1",
        "customerId": "cst_fictief1",
        "metadata": {"household_id": 2},
        "amount": {"currency": "EUR", "value": "3.00"},
    }
    anon_client.post("/billing/webhook/mollie", data={"id": "tr_rec1"})
    billing = anon_client.get("/billing").json()
    assert billing["status"] == "past_due" and billing["read_only"] is False


@pytest.mark.db
def test_webhook_ignores_unknown_or_foreign_payments(
    clean_db: None, public: None, anon_client: TestClient, mollie: FakeMollie
) -> None:
    _verified(anon_client)
    mollie.payments["tr_other"] = {
        "id": "tr_other",
        "status": "paid",
        "sequenceType": "first",
        "customerId": "cst_iemand_anders",
        "metadata": {"household_id": 2, "plan": "plus"},
        "amount": {"currency": "EUR", "value": "6.00"},
    }
    assert anon_client.post("/billing/webhook/mollie", data={"id": "tr_other"}).status_code == 200
    assert (
        anon_client.post("/billing/webhook/mollie", data={"id": "niet-geldig"}).status_code == 200
    )
    with household_session(2) as s:
        assert s.scalar(select(Subscription)).status == "trialing"  # type: ignore[union-attr]


@pytest.mark.db
def test_expired_household_is_read_only(
    clean_db: None, public: None, anon_client: TestClient
) -> None:
    _verified(anon_client)
    _login(anon_client)
    with household_session(2) as s:
        s.execute(update(Subscription).values(trial_ends_at=datetime.now(UTC) - timedelta(days=8)))
        s.commit()
    assert anon_client.get("/auth/status").json()["read_only"] is True
    res = anon_client.post("/categories", json={"name": "Hobby", "kind": "expense"})
    assert res.status_code == 402
    assert "Plan en betaling" in res.json()["detail"]
    # Lezen, exporteren en het eigen account blijven werken.
    assert anon_client.get("/accounts").status_code == 200
    assert anon_client.get("/data/export/transactions").status_code == 200
    assert anon_client.get("/billing").json()["status"] == "expired"


@pytest.mark.db
def test_grace_period_keeps_access(clean_db: None, public: None, session: Session) -> None:
    from app.services.households import create_household

    household = create_household(session, "Respijt")
    session.add(
        Subscription(
            household_id=household.id,
            plan_code="trial",
            status="trialing",
            trial_ends_at=datetime.now(UTC) - timedelta(days=2),
        )
    )
    session.commit()
    state = billing_state(session, household.id)
    assert state.status == "past_due" and state.read_only is False


@pytest.mark.db
def test_operator_household_is_exempt(clean_db: None, public: None, session: Session) -> None:
    state = billing_state(session, 1)
    assert state.enabled is False and state.read_only is False
    assert account_limit_error(session, 1, {f"h{i}" for i in range(20)}) is None


@pytest.mark.db
def test_account_limit_blocks_import(clean_db: None, public: None, anon_client: TestClient) -> None:
    _verified(anon_client)
    with household_session(2) as s:
        s.execute(
            update(Subscription).values(
                plan_code="basis",
                status="active",
                current_period_end=datetime.now(UTC) + timedelta(days=20),
            )
        )
        s.commit()
        assert account_limit_error(s, 2, {"a", "b", "c", "d"}) is None
        assert "maximaal 4 rekeningen" in (
            account_limit_error(s, 2, {"a", "b", "c", "d", "e"}) or ""
        )


@pytest.mark.db
def test_user_limit_on_invitations(clean_db: None, public: None, anon_client: TestClient) -> None:
    _admin_with_2fa(anon_client)
    with household_session(2) as s:
        s.execute(
            update(Subscription).values(
                plan_code="basis",
                status="active",
                current_period_end=datetime.now(UTC) + timedelta(days=20),
            )
        )
        s.commit()
    assert anon_client.post("/users/invitations", json={"role": "member"}).status_code == 201
    res = anon_client.post("/users/invitations", json={"role": "member"})
    assert res.status_code in (409, 422) and "maximaal 2 gebruikers" in res.json()["detail"]


# --- Hardening -----------------------------------------------------------------------------


@pytest.mark.db
def test_rate_limit_per_ip(clean_db: None, public: None, anon_client: TestClient) -> None:
    codes = [
        anon_client.post("/auth/login", json={"username": f"u{i}", "password": "x"}).status_code
        for i in range(31)
    ]
    assert codes[:30] == [401] * 30 and codes[30] == 429


def test_client_ip_uses_forwarded_only_when_trusted(monkeypatch: pytest.MonkeyPatch) -> None:
    from starlette.requests import Request

    from app.core.ratelimit import client_ip

    scope = {
        "type": "http",
        "headers": [(b"x-forwarded-for", b"203.0.113.9, 198.51.100.7")],
        "client": ("10.0.0.2", 1234),
    }
    assert client_ip(Request(scope)) == "10.0.0.2"
    monkeypatch.setenv("FINANCEOS_TRUST_FORWARDED", "true")
    get_settings.cache_clear()
    try:
        assert client_ip(Request(scope)) == "198.51.100.7"
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_console_mail_refused_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FINANCEOS_MAIL_BACKEND", "console")
    monkeypatch.setenv("FINANCEOS_ENV", "production")
    get_settings.cache_clear()
    try:
        with pytest.raises(mailer.MailNotConfiguredError):
            mailer.send_mail("a@example.test", "x", "y")
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_app_builds() -> None:
    assert create_app()
