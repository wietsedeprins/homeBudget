"""Sprint 5: meldingen, importdetectie, controles, rapporten, back-ups en geplande taken.

Alle gegevens zijn fictief (zie ``kbc_builder``).
"""

import os
import re
import shutil
import subprocess
import time
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.cli import main as cli_main
from app.core.config import Settings, get_settings
from app.models import Import, JobRun, Notification, Report
from app.services import backup
from app.services.checks import daily_checks
from app.services.import_scan import SETTLE_SECONDS, scan_imports
from app.services.jobs import JobError, run_job
from app.services.notifications import mark_read, notify, unread_count
from app.services.reports import ensure_previous_month_report
from tests.kbc_builder import MAIN, Row, build

HEAD_REVISION = max(
    p.name.split("_")[0] for p in (Path(__file__).parents[1] / "alembic" / "versions").glob("0*.py")
)

PASSPHRASE = "een-lange-fictieve-wachtwoordzin"
IBAN = re.compile(r"BE\d{2}")


def dataset() -> bytes:
    rows = [
        Row(date(2026, 11, 1), "2.800,00", "LOON NOVEMBER", counterparty="WERKGEVER NV"),
        Row(date(2026, 11, 3), "-950,00", "HUUR NOVEMBER", counterparty="VERHUURDER"),
        Row(date(2026, 11, 8), "-120,40", "BETALING DEBETKAART COLRUYT GENT"),
        Row(
            date(2026, 11, 15), "-13,99", "BETALING DEBETKAART NETFLIX.COM", counterparty="NETFLIX"
        ),
        Row(
            date(2026, 10, 15), "-13,99", "BETALING DEBETKAART NETFLIX.COM", counterparty="NETFLIX"
        ),
        Row(date(2026, 9, 15), "-13,99", "BETALING DEBETKAART NETFLIX.COM", counterparty="NETFLIX"),
        Row(date(2026, 12, 1), "2.800,00", "LOON DECEMBER", counterparty="WERKGEVER NV"),
        Row(date(2026, 12, 4), "-180,00", "BETALING DEBETKAART DELHAIZE GENT"),
        Row(
            date(2026, 12, 15), "-15,99", "BETALING DEBETKAART NETFLIX.COM", counterparty="NETFLIX"
        ),
    ]
    return build(rows)


@pytest.fixture
def configure(monkeypatch: pytest.MonkeyPatch) -> Iterator[object]:
    """Instellingen tijdelijk aanpassen via environment variables."""

    def apply(**values: str) -> Settings:
        for key, value in values.items():
            monkeypatch.setenv(key.upper(), value)
        get_settings.cache_clear()
        return get_settings()

    yield apply
    monkeypatch.undo()
    get_settings.cache_clear()


def _write_old(path: Path, data: bytes) -> Path:
    path.write_bytes(data)
    old = time.time() - SETTLE_SECONDS - 5
    os.utime(path, (old, old))
    return path


# --- Zonder database ------------------------------------------------------------------------
def test_encrypt_roundtrip_and_wrong_passphrase() -> None:
    blob = backup.encrypt(b"geheim", PASSPHRASE.encode())
    assert blob.startswith(backup.MAGIC) and b"geheim" not in blob
    assert backup.decrypt(blob, PASSPHRASE.encode()) == b"geheim"
    with pytest.raises(backup.BackupError, match="Wachtwoordzin onjuist"):
        backup.decrypt(blob, b"een-andere-wachtwoordzin!")
    tampered = blob[:-1] + bytes([blob[-1] ^ 1])
    with pytest.raises(backup.BackupError):
        backup.decrypt(tampered, PASSPHRASE.encode())
    with pytest.raises(backup.BackupError, match="Geen geldig"):
        backup.decrypt(b"iets anders", PASSPHRASE.encode())


def test_pack_unpack() -> None:
    manifest = {"format": 1, "counts": {"transactions": 3}}
    assert backup.unpack(backup.pack(manifest, b"DUMP")) == (manifest, b"DUMP")


def test_passphrase_required_and_long_enough(configure, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    settings = configure(financeos_backup_dir=str(tmp_path), financeos_backup_passphrase="")
    with pytest.raises(backup.BackupError, match="niet ingesteld"):
        backup.create_backup(settings)
    settings = configure(financeos_backup_passphrase="te-kort")
    with pytest.raises(backup.BackupError, match="te kort"):
        backup.create_backup(settings)


def test_list_and_prune_backups(configure, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    settings = configure(financeos_backup_dir=str(tmp_path), financeos_backup_keep="2")
    for day in (1, 2, 3):
        (tmp_path / f"financeos-202612{day:02d}-020000.fosbak").write_bytes(b"x")
    (tmp_path / "ander-bestand.txt").write_bytes(b"blijft")
    assert [f.name[10:18] for f in backup.list_backups(settings)] == [
        "20261203",
        "20261202",
        "20261201",
    ]
    assert backup.prune_backups(settings) == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "ander-bestand.txt",
        "financeos-20261202-020000.fosbak",
        "financeos-20261203-020000.fosbak",
    ]


def test_backup_due() -> None:
    now = datetime(2026, 12, 17, 12, tzinfo=UTC)
    assert backup.backup_due(None, now, 24)
    assert not backup.backup_due(now - timedelta(hours=10), now, 24)
    assert backup.backup_due(now - timedelta(hours=24), now, 24)


# --- Meldingen ------------------------------------------------------------------------------
@pytest.mark.db
@pytest.mark.usefixtures("clean_db")
class TestNotifications:
    def test_dedup_and_read(self, session: Session) -> None:
        assert notify(session, "x", "info", "Eerste", dedup_key="k1")
        assert not notify(session, "x", "info", "Eerste opnieuw", dedup_key="k1")
        assert notify(session, "x", "warning", "Zonder sleutel")
        assert notify(session, "x", "warning", "Zonder sleutel")
        session.commit()
        assert unread_count(session) == 3
        first = session.scalar(select(Notification.id).where(Notification.dedup_key == "k1"))
        assert mark_read(session, first) == 1
        assert mark_read(session, first) == 0
        assert mark_read(session) == 2
        session.commit()
        assert unread_count(session) == 0
        with pytest.raises(ValueError):
            notify(session, "x", "kritiek", "?")

    def test_api(self, client: TestClient, session: Session) -> None:
        notify(session, "x", "info", "Hallo", "Tekst", link="/import")
        notify(session, "y", "error", "Fout")
        session.commit()
        body = client.get("/notifications").json()
        assert body["unread"] == 2 and [n["title"] for n in body["items"]] == ["Fout", "Hallo"]
        assert client.get("/notifications/unread-count").json() == {"unread": 2}
        nid = body["items"][0]["id"]
        assert client.post(f"/notifications/{nid}/read").json() == {"updated": 1}
        assert len(client.get("/notifications?unread_only=true").json()["items"]) == 1
        assert client.post("/notifications/read-all").json() == {"updated": 1}
        assert client.get("/notifications/unread-count").json() == {"unread": 0}

    def test_requires_login(self, anon_client: TestClient) -> None:
        for path in ("/notifications", "/reports", "/system/status"):
            assert anon_client.get(path).status_code == 401
        assert anon_client.post("/system/backup").status_code == 401


# --- Geplande taken -------------------------------------------------------------------------
@pytest.mark.db
@pytest.mark.usefixtures("clean_db")
class TestJobs:
    def test_success_and_failure(self, session: Session) -> None:
        ok = run_job(session, "daily_checks", lambda s: "prima")
        assert (ok.status, ok.message) == ("ok", "prima") and ok.finished_at is not None

        def boom(s: Session) -> str:
            raise RuntimeError("BE68539007547034 mag nergens verschijnen")

        failed = run_job(session, "backup", boom)
        assert failed.status == "failed"
        assert failed.message == "Onverwachte fout (RuntimeError)"
        assert run_job(session, "backup", boom).status == "failed"
        notes = session.scalars(select(Notification)).all()
        assert len(notes) == 1  # hoogstens één foutmelding per taak per dag
        assert notes[0].title == "Back-up mislukt" and "BE68" not in notes[0].body

        def expected(s: Session) -> str:
            raise JobError("Duidelijke uitleg")

        assert run_job(session, "restore_test", expected).message == "Duidelijke uitleg"


# --- Importdetectie -------------------------------------------------------------------------
@pytest.mark.db
@pytest.mark.usefixtures("clean_db")
class TestImportScan:
    def test_scan(self, session: Session, tmp_path: Path) -> None:
        _write_old(tmp_path / "kbc-export.csv", dataset())
        _write_old(tmp_path / "kapot.csv", b"dit is geen KBC-export\n1;2;3")
        (tmp_path / "nog-bezig.csv").write_bytes(dataset() + b"\n")  # net gewijzigd
        _write_old(tmp_path / ".verborgen.csv", dataset())
        _write_old(tmp_path / "notities.pdf", b"%PDF")
        (tmp_path / "submap").mkdir()

        result = scan_imports(session, tmp_path)
        assert len(result.imported) == 1 and len(result.failed) == 1
        assert result.skipped_other == 1
        statuses = dict(session.execute(select(Import.filename, Import.status)).all())
        assert statuses == {"kbc-export.csv": "completed", "kapot.csv": "failed"}
        titles = sorted(n.title for n in session.scalars(select(Notification)))
        assert titles == ["Automatische import mislukt", "Nieuwe import: 9 verrichting(en)"]

        again = scan_imports(session, tmp_path)
        assert again.imported == [] and again.failed == [] and again.skipped_known == 2

        # Een nieuwere, overlappende export wordt ingelezen zonder dubbels.
        later = time.time() + 60
        third = scan_imports(session, tmp_path, now=later)
        assert len(third.imported) == 1
        record = session.get(Import, third.imported[0])
        assert record is not None and record.rows_imported == 0 and record.rows_duplicate == 9

    def test_missing_directory(self, session: Session, tmp_path: Path) -> None:
        assert scan_imports(session, tmp_path / "bestaat-niet").message().startswith("0 nieuw")

    def test_api_and_cli(
        self,
        client: TestClient,
        configure,
        tmp_path: Path,  # type: ignore[no-untyped-def]
    ) -> None:
        configure(financeos_import_dir=str(tmp_path))
        _write_old(tmp_path / "a.csv", dataset())
        run = client.post("/system/import-scan").json()
        assert run["status"] == "ok" and run["label"] == "Importdetectie"
        assert run["message"].startswith("1 nieuw")
        assert cli_main(["scan-imports"]) == 0
        status = client.get("/system/status").json()
        assert status["last_import_scan"]["message"].startswith("0 nieuw")
        assert status["last_import_at"] is not None


# --- Controles en rapporten -----------------------------------------------------------------
@pytest.fixture
def loaded(client: TestClient) -> TestClient:
    assert (
        client.post("/imports", files={"file": ("t.csv", dataset(), "text/csv")}).status_code == 201
    )
    groceries = next(
        c["id"] for c in client.get("/categories").json() if c["name"] == "Boodschappen"
    )
    client.post(
        "/budgets", json={"category_id": groceries, "amount": "150.00", "start_month": "2026-11"}
    )
    return client


@pytest.mark.db
@pytest.mark.usefixtures("clean_db")
class TestChecksAndReports:
    def test_daily_checks(self, loaded: TestClient, session: Session, configure) -> None:  # type: ignore[no-untyped-def]
        configure(financeos_backup_passphrase="", financeos_secret_key="k" * 40)
        now = datetime(2026, 12, 17, 9, tzinfo=UTC)
        assert daily_checks(session, now) == "3 nieuwe melding(en)"
        notes = {n.kind: n for n in session.scalars(select(Notification))}
        assert set(notes) == {"budget_over", "price_change", "backup_unconfigured"}
        assert notes["budget_over"].title == "Budget Boodschappen overschreden"
        assert "€ 180,00 besteed van € 150,00" in notes["budget_over"].body
        assert notes["price_change"].body.startswith("Van € 13,99 naar € 15,99")
        assert daily_checks(session, now) == "0 nieuwe melding(en)"
        # Drie weken later: herinnering om opnieuw te exporteren.
        later = datetime.now(UTC) + timedelta(days=21)
        daily_checks(session, later)
        stale = session.scalar(select(Notification).where(Notification.kind == "stale_import"))
        assert stale is not None and "21 dagen" in stale.body
        for n in session.scalars(select(Notification)):
            assert not IBAN.search(n.title + n.body)

    def test_previous_month_report(self, loaded: TestClient, session: Session) -> None:
        # December is nog bezig; november is volledig (er zijn verrichtingen in december).
        assert "aangemaakt" in ensure_previous_month_report(session, date(2026, 12, 17))
        assert "bestaat al" in ensure_previous_month_report(session, date(2026, 12, 18))
        # Januari: december heeft nog geen latere verrichtingen, dus nog geen rapport.
        assert "nog niet volledig" in ensure_previous_month_report(session, date(2027, 1, 3))
        report = session.scalar(select(Report))
        assert report is not None and report.title == "Maandrapport november 2026"
        assert report.content["summary"]["expenses"] == "1084.39"
        assert session.scalar(select(Notification.title)) == "Maandrapport november 2026 is klaar"

    def test_reports_api(self, loaded: TestClient) -> None:
        r = loaded.post("/reports/monthly?month=2026-11")
        assert r.status_code == 201
        report = r.json()
        assert report["period_start"] == "2026-11-01" and report["period_end"] == "2026-11-30"
        assert report["content"]["summary"]["income"] == "2800.00"
        again = loaded.post("/reports/monthly?month=2026-11").json()
        assert again["id"] == report["id"]  # vervangen, niet verdubbeld
        assert [x["title"] for x in loaded.get("/reports").json()] == ["Maandrapport november 2026"]
        assert loaded.get(f"/reports/{report['id']}").json()["content"]["month"] == "2026-11"
        md = loaded.get(f"/reports/{report['id']}/markdown")
        assert md.status_code == 200 and md.headers["content-type"].startswith("text/markdown")
        assert "attachment" in md.headers["content-disposition"]
        text_md = md.text
        assert text_md.startswith("# Maandrapport november 2026")
        assert "| Uitgaven | € 1.084,39 |" in text_md
        assert "| Boodschappen | € 120,40 |" in text_md and "bijna op" in text_md
        assert not IBAN.search(text_md) and MAIN not in text_md
        assert loaded.get("/reports/999").status_code == 404
        assert loaded.post("/reports/monthly?month=2026-13").status_code == 422

    def test_cli_report(self, loaded: TestClient, capsys: pytest.CaptureFixture[str]) -> None:
        assert cli_main(["report", "2026-12"]) == 0
        assert "Maandrapport december 2026 opgeslagen" in capsys.readouterr().out
        assert cli_main(["report", "december"]) == 1


# --- Back-ups met PostgreSQL ----------------------------------------------------------------
def _pg_tools_usable() -> bool:
    settings = get_settings()
    tool = (
        Path(settings.financeos_pg_bin_dir) / "pg_dump"
        if settings.financeos_pg_bin_dir
        else shutil.which("pg_dump")
    )
    if not tool or not Path(tool).exists():
        return False
    out = subprocess.run([str(tool), "--version"], capture_output=True, text=True, check=False)  # noqa: S603
    match = re.search(r"(\d+)\.", out.stdout)
    engine = create_engine(settings.database_url)
    try:
        with engine.connect() as conn:
            server = int(conn.execute(text("SHOW server_version_num")).scalar()) // 10000
    finally:
        engine.dispose()
    return bool(match) and int(match.group(1)) >= server


@pytest.fixture
def pg_backup(configure, tmp_path: Path, database: None) -> Settings:  # type: ignore[no-untyped-def]
    if not _pg_tools_usable():
        pytest.skip("pg_dump/pg_restore (versie ≥ server) niet beschikbaar")
    return configure(
        financeos_backup_dir=str(tmp_path),
        financeos_backup_passphrase=PASSPHRASE,
        financeos_backup_keep="3",
    )


@pytest.mark.db
@pytest.mark.usefixtures("clean_db")
class TestBackups:
    def test_backup_and_restore_test(
        self, loaded: TestClient, pg_backup: Settings, tmp_path: Path
    ) -> None:
        path = backup.create_backup(pg_backup)
        assert path.parent == tmp_path and oct(path.stat().st_mode & 0o777) == "0o600"
        raw = path.read_bytes()
        assert b"NETFLIX" not in raw and b"Boodschappen" not in raw
        manifest, dump = backup.read_backup(path, pg_backup)
        assert manifest["revision"] == HEAD_REVISION  # huidige migratiekop
        assert manifest["counts"]["transactions"] == 9
        assert manifest["secret_key_fingerprint"] == backup.key_fingerprint(pg_backup)
        assert dump.startswith(b"PGDMP")
        message = backup.restore_test(pg_backup)
        assert "9 verrichting(en)" in message and "identiek" in message
        # De tijdelijke database is opgeruimd.
        engine = create_engine(pg_backup.database_url.set(database="postgres"))
        with engine.connect() as conn:
            names = conn.execute(text("SELECT datname FROM pg_database")).scalars().all()
        engine.dispose()
        assert not any(n.endswith(backup.RESTORE_TEST_SUFFIX) for n in names)

    def test_restore_test_detects_mismatch(self, loaded: TestClient, pg_backup: Settings) -> None:
        path = backup.create_backup(pg_backup)
        manifest, dump = backup.read_backup(path, pg_backup)
        manifest["counts"]["transactions"] = 10
        path.write_bytes(backup.encrypt(backup.pack(manifest, dump), PASSPHRASE.encode()))
        with pytest.raises(backup.BackupError, match="transactions"):
            backup.restore_test(pg_backup)

    def test_system_api(self, loaded: TestClient, pg_backup: Settings) -> None:
        run = loaded.post("/system/backup").json()
        assert run["status"] == "ok" and run["message"].endswith(".fosbak gemaakt")
        assert loaded.post("/system/restore-test").json()["status"] == "ok"
        status = loaded.get("/system/status").json()
        b = status["backups"]
        assert b["configured"] and len(b["files"]) == 1 and b["keep"] == 3
        assert b["last_backup"]["label"] == "Back-up"
        assert b["last_restore_test"]["status"] == "ok"
        assert PASSPHRASE not in str(status)

    def test_restore_swaps_database(
        self,
        loaded: TestClient,
        pg_backup: Settings,
        configure,
        capsys: pytest.CaptureFixture[str],  # type: ignore[no-untyped-def]
    ) -> None:
        path = backup.create_backup(pg_backup)
        # Herstel naar een aparte database, zodat de testdatabase zelf blijft staan.
        target = pg_backup.postgres_db + "_swap"
        admin = create_engine(
            pg_backup.database_url.set(database="postgres"), isolation_level="AUTOCOMMIT"
        )
        with admin.connect() as conn:
            for name in (target, target + "_voor_herstel"):
                conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
            conn.execute(text(f'CREATE DATABASE "{target}"'))
        try:
            settings = configure(postgres_db=target)
            assert cli_main(["restore", str(path), "--yes"]) == 0
            out = capsys.readouterr().out
            assert "9 verrichtingen" in out and "_voor_herstel" in out
            engine = create_engine(settings.database_url)
            with engine.connect() as conn:
                assert conn.execute(text("SELECT count(*) FROM transactions")).scalar() == 9
            engine.dispose()
            # Verkeerde sleutel: weigeren tenzij expliciet bevestigd.
            configure(financeos_secret_key="een-andere-sleutel")
            assert cli_main(["restore", str(path), "--yes"]) == 1
            assert "FINANCEOS_SECRET_KEY verschilt" in capsys.readouterr().err
        finally:
            with admin.connect() as conn:
                for name in (target, target + "_voor_herstel", target + "_herstel_nieuw"):
                    conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
            admin.dispose()

    def test_maintenance(self, loaded: TestClient, pg_backup: Settings, session: Session) -> None:
        from app.scheduler import maintenance

        now = datetime.now(UTC)
        runs = {r.job: r.status for r in maintenance(session, now)}
        assert runs == {
            "daily_checks": "ok",
            "monthly_report": "ok",
            "backup": "ok",
            "restore_test": "ok",
        }
        assert maintenance(session, now + timedelta(minutes=5)) == []  # niets meer te doen
        later = {r.job for r in maintenance(session, now + timedelta(days=1, hours=1))}
        assert later == {"daily_checks", "monthly_report", "backup"}
        assert session.scalar(select(JobRun).where(JobRun.status == "failed")) is None


@pytest.mark.db
@pytest.mark.usefixtures("clean_db")
def test_weak_secret_key_warning(session: Session, configure) -> None:  # type: ignore[no-untyped-def]
    from app.services.checks import check_secret_key

    configure(financeos_secret_key="change-me")
    assert check_secret_key(session) == 1
    assert check_secret_key(session) == 0  # één keer
    configure(financeos_secret_key="0123456789abcdef" * 4)
    session.execute(text("DELETE FROM notifications"))
    assert check_secret_key(session) == 0


@pytest.mark.db
@pytest.mark.usefixtures("clean_db")
def test_prune_history(session: Session, client: TestClient) -> None:
    from app.services.jobs import prune_history

    now = datetime.now(UTC)
    for job, age in (("import_scan", 3), ("import_scan", 0), ("backup", 10), ("backup", 200)):
        session.add(JobRun(job=job, status="ok", started_at=now - timedelta(days=age)))
    notify(session, "x", "info", "oud gelezen")
    notify(session, "x", "info", "oud ongelezen")
    session.flush()
    old = session.scalar(select(Notification).where(Notification.title == "oud gelezen"))
    assert old is not None
    old.read_at = now - timedelta(days=200)
    session.commit()
    assert prune_history(session, now) == 3
    session.commit()
    left = sorted((r.job, (now - r.started_at).days) for r in session.scalars(select(JobRun)))
    assert left == [("backup", 10), ("import_scan", 0)]
    assert [n.title for n in session.scalars(select(Notification))] == ["oud ongelezen"]
    # De importscan staat niet bij de recente taken (wel apart als laatste scan).
    status = client.get("/system/status").json()
    assert [j["job"] for j in status["recent_jobs"]] == ["backup"]
    assert status["last_import_scan"]["job"] == "import_scan"
