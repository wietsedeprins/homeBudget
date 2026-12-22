"""Integratietests over de hele FinanceOS-stack (zie README.md in deze map).

Draait enkel via ``scripts/integration-test.sh``: die start een aparte stack en zet de
variabelen ``FOS_IT_*``. Alle gegevens zijn fictief (voorbeeld-IBAN's, verzonnen bedragen).
De tests hangen van elkaar af en lopen in volgorde.
"""

import http.cookiejar
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest

BACKEND = os.environ.get("FOS_IT_BACKEND", "")
FRONTEND = os.environ.get("FOS_IT_FRONTEND", "")
IMPORTS = Path(os.environ.get("FOS_IT_IMPORTS", "/nonexistent"))
BACKUPS = Path(os.environ.get("FOS_IT_BACKUPS", "/nonexistent"))
COMPOSE = os.environ.get("FOS_IT_COMPOSE", "").split()
ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.skipif(
    not (BACKEND and FRONTEND and COMPOSE), reason="enkel via scripts/integration-test.sh"
)

MAIN = "BE68539007547034"  # voorbeeld-IBAN (geen echte rekening)
SAVINGS = "BE43068999999501"
HEADER = (
    "Rekeningnummer;Rubrieknaam;Naam;Munt;Afschriftnummer;Datum;Omschrijving;Valuta;Bedrag;"
    "Saldo;credit;debet;rekeningnummer tegenpartij;BIC tegenpartij;Naam tegenpartij;"
    "Adres tegenpartij;gestructureerde mededeling;Vrije mededeling"
)
ROWS = [
    ("01/11/2026", "2.800,00", "LOON NOVEMBER", "WERKGEVER NV", ""),
    ("03/11/2026", "-950,00", "HUUR NOVEMBER", "VERHUURDER", ""),
    ("08/11/2026", "-120,40", "BETALING DEBETKAART COLRUYT GENT", "", ""),
    ("15/11/2026", "-13,99", "BETALING DEBETKAART NETFLIX.COM", "NETFLIX", ""),
    ("20/11/2026", "-500,00", "NAAR SPAARREKENING", "", SAVINGS),
    ("01/12/2026", "2.800,00", "LOON DECEMBER", "WERKGEVER NV", ""),
    ("04/12/2026", "-180,00", "BETALING DEBETKAART DELHAIZE GENT", "", ""),
]
# Laatste migratie (bestanden heten NNNN_beschrijving.py).
HEAD = max(p.name[:4] for p in (ROOT / "apps/backend/alembic/versions").glob("[0-9]*.py"))
PASSWORD = "integratie-wachtwoord-123"  # noqa: S105 – fictief, enkel voor de wegwerpstack
STATE: dict[str, Any] = {}


def csv_bytes() -> bytes:
    lines = [HEADER]
    for day, amount, desc, cp, cp_iban in ROWS:
        lines.append(
            f"{MAIN};Zichtrekening;X;EUR;1;{day};{desc};{day};{amount};;;;{cp_iban};;{cp};;;"
        )
    return "\n".join(lines).encode()


class Http:
    """Mini-client met cookies (stdlib), via de frontend-proxy zoals de browser."""

    def __init__(self) -> None:
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def request(
        self, method: str, url: str, body: Any = None, headers: dict[str, str] | None = None
    ) -> tuple[int, dict[str, str], bytes]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)  # noqa: S310 – lokale URL
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if method != "GET":
            req.add_header("Origin", FRONTEND)
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            with self.opener.open(req, timeout=120) as res:
                return res.status, {k.lower(): v for k, v in res.headers.items()}, res.read()
        except urllib.error.HTTPError as exc:
            return exc.code, {k.lower(): v for k, v in exc.headers.items()}, exc.read()
        except OSError:  # verbinding verbroken (bv. tijdens een herstart)
            return 0, {}, b""

    def api(self, method: str, path: str, body: Any = None, expect: int = 200) -> Any:
        status, _, raw = self.request(method, f"{FRONTEND}/api/backend{path}", body)
        assert status == expect, (method, path, status, raw[:300])
        return json.loads(raw) if raw else None


def compose(*args: str, stdin: bytes | None = None) -> str:
    result = subprocess.run(  # noqa: S603
        [*COMPOSE, *args], input=stdin, capture_output=True, check=False, timeout=600
    )
    assert result.returncode == 0, result.stderr.decode()[-500:]
    return result.stdout.decode()


def no_full_iban(raw: bytes | str) -> None:
    text = raw.decode() if isinstance(raw, bytes) else raw
    assert MAIN not in text and SAVINGS not in text
    assert not re.search(r"BE\d{14}", text)


def wait_ready(web: Http, timeout: float = 120) -> None:
    """Wachten tot de backend (via de frontend-proxy) weer antwoordt."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if web.request("GET", f"{FRONTEND}/api/backend/health/ready")[0] == 200:
            return
        time.sleep(2)
    raise AssertionError("backend niet opnieuw beschikbaar")


@pytest.fixture(scope="module")
def web() -> Http:
    return Http()


def test_health_and_headers(web: Http) -> None:
    status, headers, raw = web.request("GET", f"{BACKEND}/health/ready")
    body = json.loads(raw)
    assert status == 200 and body["database"] == "ok" and body["migration_revision"] == HEAD
    assert headers["cache-control"] == "no-store" and headers["x-frame-options"] == "DENY"
    status, headers, _ = web.request("GET", f"{FRONTEND}/")
    assert status == 200
    assert "frame-ancestors 'none'" in headers["content-security-policy"]
    assert headers["x-content-type-options"] == "nosniff"
    for page in ("/meldingen", "/rapporten", "/systeem", "/transacties"):
        assert web.request("GET", f"{FRONTEND}{page}")[0] == 200


def test_login_required_then_setup(web: Http) -> None:
    status, _, _ = web.request("GET", f"{FRONTEND}/api/backend/accounts")
    assert status == 401
    out = web.api("POST", "/auth/setup", {"username": "test", "password": PASSWORD}, expect=201)
    assert out["authenticated"] is True
    assert web.api("GET", "/system/status")["scheduler_enabled"] is True


def test_automatic_import(web: Http) -> None:
    path = IMPORTS / "kbc-export-fictief.csv"
    path.write_bytes(csv_bytes())
    old = time.time() - 120
    os.utime(path, (old, old))
    run = web.api("POST", "/system/import-scan")
    assert run["status"] == "ok" and run["message"].startswith("1 nieuw"), run
    again = web.api("POST", "/system/import-scan")
    assert again["message"].startswith("0 nieuw") and "1 al gekend" in again["message"]
    notes = web.api("GET", "/notifications")["items"]
    assert any(n["title"] == "Nieuwe import: 7 verrichting(en)" for n in notes)
    for n in notes:
        no_full_iban(n["title"] + n["body"])


def test_data_is_masked_and_exact(web: Http) -> None:
    status, _, raw = web.request("GET", f"{FRONTEND}/api/backend/accounts")
    assert status == 200
    no_full_iban(raw)
    assert json.loads(raw)[0]["iban_masked"] == "BE** **** **** 7034"
    summary = web.api("GET", "/summary/monthly?month=2026-11")
    assert summary["income"] == "2800.00"
    status, _, raw = web.request("GET", f"{FRONTEND}/api/backend/transactions?limit=50")
    no_full_iban(raw)


def test_monthly_report(web: Http) -> None:
    report = web.api("POST", "/reports/monthly?month=2026-11", expect=201)
    assert report["title"] == "Maandrapport november 2026"
    status, headers, raw = web.request(
        "GET", f"{FRONTEND}/api/backend/reports/{report['id']}/markdown"
    )
    assert status == 200 and headers["content-type"].startswith("text/markdown")
    assert raw.decode().startswith("# Maandrapport november 2026")
    no_full_iban(raw)


def test_accounts_scope_and_savings(web: Http) -> None:
    account = web.api("GET", "/accounts")[0]
    assert account["kind"] == "checking" and account["is_hidden"] is False
    changed = web.api("PATCH", f"/accounts/{account['id']}", {"kind": "joint"})
    assert changed["kind"] == "joint"
    joint = web.api("GET", "/summary/monthly?month=2026-11&account_kind=joint")
    assert joint["income"] == "2800.00"
    web.api("PATCH", f"/accounts/{account['id']}", {"is_hidden": True})
    assert web.api("GET", "/summary/monthly?month=2026-11")["income"] == "0.00"
    web.api("PATCH", f"/accounts/{account['id']}", {"is_hidden": False, "kind": "checking"})
    assert web.api("GET", "/summary/monthly?month=2026-11")["income"] == "2800.00"

    status, _, raw = web.request("GET", f"{FRONTEND}/api/backend/savings/opportunities")
    assert status == 200
    no_full_iban(raw)
    report = json.loads(raw)
    assert report["scope_label"] == "Alle rekeningen" and report["method"]


def test_cashflow_forecast(web: Http) -> None:
    account = web.api("GET", "/accounts")[0]
    changed = web.api("PATCH", f"/accounts/{account['id']}", {"low_balance_threshold": "150.00"})
    assert changed["low_balance_threshold"] == "150.00"
    status, _, raw = web.request("GET", f"{FRONTEND}/api/backend/forecast/cashflow?days=30")
    assert status == 200
    no_full_iban(raw)
    report = json.loads(raw)
    assert report["horizon_days"] == 30 and report["method"]
    # Het fictieve bestand bevat geen saldi: de rekening wordt gemeld, niet stil weggelaten.
    assert report["skipped"] and report["start_date"] is None
    web.api("PATCH", f"/accounts/{account['id']}", {"low_balance_threshold": None})


def test_household_and_export(web: Http) -> None:
    account = web.api("GET", "/accounts")[0]
    household = web.api("POST", "/household/members", {"name": "An"}, expect=201)
    member = household["members"][0]["id"]
    web.api("PATCH", f"/accounts/{account['id']}", {"owner_member_id": member})
    overview = web.api("GET", "/household/overview?month=2026-11")
    an = next(g for g in overview["groups"] if g["label"] == "An")
    assert an["income"] == "2800.00" and overview["total"]["income"] == "2800.00"
    split = web.api("GET", "/household/split")
    assert any("Geen gezamenlijke rekening" in n for n in split["notes"])

    status, headers, raw = web.request(
        "GET", f"{FRONTEND}/api/backend/data/export/transactions?date_from=2026-11-01"
    )
    assert status == 200 and "attachment" in headers["content-disposition"]
    assert raw.startswith("\ufeff".encode()) and b"LOON NOVEMBER" in raw
    no_full_iban(raw)
    assert raw.decode("utf-8-sig").count("\n") == len(ROWS) + 1  # kop + alle verrichtingen


def test_mcp_token_api_and_server() -> None:
    out = compose("exec", "-T", "backend", "python", "-m", "app.cli", "create-token", "it")
    token = next(line for line in out.splitlines() if line.startswith("fos_"))
    STATE["token"] = token
    req = urllib.request.Request(  # noqa: S310
        f"{BACKEND}/mcp/report/monthly?month=2026-11",
        headers={"Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:  # noqa: S310
        raw = res.read()
    data = json.loads(raw)
    assert data["summary"]["income"] == "2800.00" and data["meta"]["last_import_at"]
    no_full_iban(raw)

    env = {
        **os.environ,
        "FINANCEOS_API_URL": BACKEND,
        "FINANCEOS_API_TOKEN": token,
    }
    result = subprocess.run(  # noqa: S603
        ["node", "scripts/smoke.mjs", "--json"],  # noqa: S607
        cwd=ROOT / "apps" / "mcp-server",
        env=env,
        capture_output=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout.decode() + result.stderr.decode()[-500:]
    smoke = json.loads(result.stdout)
    assert len(smoke["tools"]) == 12
    assert all(t["ok"] and t["readOnly"] and t["hasMeta"] for t in smoke["tools"]), smoke
    assert smoke["prompts"] == ["maandrapport"]
    assert token not in result.stderr.decode()


def test_mcp_routes_via_frontend_proxy() -> None:
    """Thuisserver: de MCP-server op de Mac praat via de frontend-proxy (/api/backend/mcp)."""
    token = STATE["token"]

    def get(path: str, auth: str | None) -> int:
        headers = {"Authorization": auth} if auth else {}
        url = f"{FRONTEND}/api/backend{path}"
        req = urllib.request.Request(url, headers=headers)  # noqa: S310
        try:
            with urllib.request.urlopen(req, timeout=30) as res:  # noqa: S310
                return res.status
        except urllib.error.HTTPError as err:
            return err.code

    assert get("/mcp/balances", f"Bearer {token}") == 200
    assert get("/mcp/balances", None) == 401
    # Het token opent enkel /mcp, niet de gewone (cookie-)routes.
    assert get("/transactions", f"Bearer {token}") == 401


def test_backup_and_restore_test(web: Http) -> None:
    run = web.api("POST", "/system/backup")
    assert run["status"] == "ok", run
    files = sorted(BACKUPS.glob("financeos-*.fosbak"))
    assert len(files) == 1
    raw = files[0].read_bytes()
    assert raw.startswith(b"FOSBAK1\n") and b"NETFLIX" not in raw and b"LOON" not in raw
    STATE["backup"] = files[0].name
    test = web.api("POST", "/system/restore-test")
    assert test["status"] == "ok" and "7 verrichting(en)" in test["message"], test


def test_restore_replaces_database(web: Http) -> None:
    # Een wijziging ná de back-up moet na herstel verdwenen zijn.
    web.api("POST", "/reports/monthly?month=2026-12", expect=201)
    assert len(web.api("GET", "/reports")) == 2
    out = compose(
        "exec", "-T", "backend", "python", "-m", "app.cli", "restore",
        f"/data/backups/{STATE['backup']}", "--yes",
    )
    assert "hersteld" in out and "7 verrichtingen" in out
    compose("restart", "backend")
    wait_ready(web)
    reports = web.api("GET", "/reports")  # sessie zat in de back-up: nog steeds aangemeld
    assert [r["title"] for r in reports] == ["Maandrapport november 2026"]
    assert web.api("GET", "/summary/monthly?month=2026-11")["income"] == "2800.00"


def test_scheduler_runs_maintenance(web: Http) -> None:
    """De scheduler start ~60 s na de backend een onderhoudsronde (controles, rapport, ...)."""
    deadline = time.time() + 150
    jobs: set[str] = set()
    while time.time() < deadline:
        status = web.api("GET", "/system/status")
        jobs = {j["job"] for j in status["recent_jobs"] if j["status"] == "ok"}
        if {"daily_checks", "monthly_report"} <= jobs:
            break
        time.sleep(5)
    assert {"daily_checks", "monthly_report"} <= jobs, jobs


def test_invitation_and_second_household(web: Http) -> None:
    """Sprint 11: een uitgenodigd lid ziet het gezin; een ander gezin ziet niets."""
    invite = web.api("POST", "/users/invitations", {"role": "member"}, expect=201)
    member = Http()
    info = member.api("GET", f"/auth/invitation?token={invite['token']}")
    assert info["role"] == "member"
    body = {"token": invite["token"], "username": "lid", "password": PASSWORD}
    assert member.api("POST", "/auth/accept-invitation", body, expect=201)["role"] == "member"
    assert len(member.api("GET", "/accounts")) == 1
    member.api("POST", "/data/wipe", {"password": PASSWORD, "confirm": "ALLES WISSEN"}, expect=403)

    out = compose(
        "exec", "-T", "backend", "python", "-m", "app.cli", "create-household", "Gezin Twee",
        "tweede", stdin=f"{PASSWORD}\n{PASSWORD}\n".encode(),
    )
    assert "Gezin Twee" in out
    other = Http()
    other.api("POST", "/auth/login", {"username": "tweede", "password": PASSWORD})
    assert other.api("GET", "/auth/status")["household_name"] == "Gezin Twee"
    assert other.api("GET", "/accounts") == []
    assert other.api("GET", "/transactions")["total"] == 0
    assert other.api("GET", "/categories")  # eigen standaardcategorieën
    assert [u["username"] for u in other.api("GET", "/users")] == ["tweede"]


def _totp(secret: str, offset: int = 0) -> str:
    """RFC 6238 (SHA-1, 30 s, 6 cijfers) met de standaardbibliotheek."""
    import base64
    import hashlib
    import hmac
    import struct

    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    step = int(time.time() // 30) + offset
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    pos = digest[-1] & 0x0F
    return str((struct.unpack(">I", digest[pos : pos + 4])[0] & 0x7FFFFFFF) % 10**6).zfill(6)


def test_public_service_defaults_and_two_factor(web: Http) -> None:
    """Sprint 12: zonder publieke modus geen registratie of abonnement; 2FA werkt via de proxy."""
    info = web.api("GET", "/public/info")
    assert info["registration_open"] is False and info["billing"] is False
    body = {"household_name": "x", "username": "nieuw", "email": "nieuw@example.test",
            "password": PASSWORD, "accept_terms": True}
    web.api("POST", "/auth/register", body, expect=404)
    assert web.api("GET", "/billing")["status"] == "free"

    member = Http()
    invite = web.api("POST", "/users/invitations", {"role": "member"}, expect=201)
    body = {"token": invite["token"], "username": "tweestap", "password": PASSWORD}
    member.api("POST", "/auth/accept-invitation", body, expect=201)
    setup = member.api("POST", "/account/2fa/setup", {"password": PASSWORD})
    codes = member.api("POST", "/account/2fa/enable", {"code": _totp(setup["secret"])})
    assert len(codes["recovery_codes"]) == 10
    fresh = Http()
    first = fresh.api("POST", "/auth/login", {"username": "tweestap", "password": PASSWORD})
    assert first["two_factor_pending"] is True and first["authenticated"] is False
    fresh.api("GET", "/accounts", expect=401)
    done = fresh.api(
        "POST", "/auth/login/totp",
        {"challenge": first["challenge"], "code": codes["recovery_codes"][0]},
    )
    assert done["authenticated"] is True
    assert fresh.api("GET", "/account")["recovery_codes_left"] == 9


def test_wipe_requires_password_then_clears_bank_data(web: Http) -> None:
    body = {"password": "fout-wachtwoord", "confirm": "ALLES WISSEN"}
    web.api("POST", "/data/wipe", body, expect=403)
    result = web.api("POST", "/data/wipe", {**body, "password": PASSWORD})
    assert result["transactions"] == len(ROWS) and result["accounts"] == 1
    assert web.api("GET", "/accounts") == [] and web.api("GET", "/imports") == []
    assert [m["name"] for m in web.api("GET", "/household")["members"]] == ["An"]
