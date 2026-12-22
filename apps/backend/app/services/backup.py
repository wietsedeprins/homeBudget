"""Versleutelde back-ups, hersteltest en herstel.

Bestandsformaat (``financeos-JJJJMMDD-UUMMSS.fosbak``)::

    MAGIC (8 bytes) | salt (16) | nonce (12) | AES-256-GCM(ciphertext + tag)

De sleutel komt uit ``FINANCEOS_BACKUP_PASSPHRASE`` via scrypt (n=2^15, r=8, p=1). De
klaartekst is ``lengte manifest (4 bytes) | manifest (JSON) | pg_dump (custom format)``.
Het manifest bevat het schema (Alembic-revisie), het aantal rijen per tabel en een
vingerafdruk van ``FINANCEOS_SECRET_KEY`` (nodig om rekeningen te blijven herkennen).
De telling en de dump komen uit dezelfde databasesnapshot, zodat de hersteltest exact kan
vergelijken. Er staat niets onversleuteld in het bestand behalve het formaat-ID.
"""

import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import shutil
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from app.core.config import Settings, get_settings
from app.services.jobs import JobError

logger = logging.getLogger(__name__)

MAGIC = b"FOSBAK1\n"
SALT_BYTES = 16
NONCE_BYTES = 12
SCRYPT = {"n": 2**15, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024, "dklen": 32}
MIN_PASSPHRASE = 16
FILENAME = re.compile(r"^financeos-\d{8}-\d{6}\.fosbak$")
RESTORE_TEST_SUFFIX = "_restoretest"
# Tabellen waarvan de hersteltest het aantal rijen vergelijkt.
COUNTED_TABLES = (
    "accounts",
    "imports",
    "transactions",
    "categories",
    "categorization_rules",
    "recurring_transactions",
    "budgets",
    "savings_goals",
    "users",
    "reports",
)
DUMP_TIMEOUT = 15 * 60


class BackupError(JobError):
    """Fout bij back-up of herstel, met een veilige boodschap."""


@dataclass(frozen=True)
class BackupFile:
    name: str
    size: int
    created_at: datetime


# --- Versleuteling --------------------------------------------------------------------------
def _passphrase(settings: Settings) -> bytes:
    value = settings.financeos_backup_passphrase.get_secret_value()
    if not value:
        raise BackupError("FINANCEOS_BACKUP_PASSPHRASE is niet ingesteld.")
    if len(value) < MIN_PASSPHRASE:
        raise BackupError(
            f"FINANCEOS_BACKUP_PASSPHRASE is te kort (minstens {MIN_PASSPHRASE} tekens)."
        )
    return value.encode()


def _key(passphrase: bytes, salt: bytes) -> bytes:
    return hashlib.scrypt(passphrase, salt=salt, **SCRYPT)


def encrypt(plaintext: bytes, passphrase: bytes) -> bytes:
    salt = secrets.token_bytes(SALT_BYTES)
    nonce = secrets.token_bytes(NONCE_BYTES)
    ciphertext = AESGCM(_key(passphrase, salt)).encrypt(nonce, plaintext, MAGIC + salt)
    return MAGIC + salt + nonce + ciphertext


def decrypt(blob: bytes, passphrase: bytes) -> bytes:
    if not blob.startswith(MAGIC) or len(blob) < len(MAGIC) + SALT_BYTES + NONCE_BYTES + 16:
        raise BackupError("Geen geldig FinanceOS-back-upbestand.")
    salt = blob[len(MAGIC) : len(MAGIC) + SALT_BYTES]
    nonce = blob[len(MAGIC) + SALT_BYTES : len(MAGIC) + SALT_BYTES + NONCE_BYTES]
    ciphertext = blob[len(MAGIC) + SALT_BYTES + NONCE_BYTES :]
    try:
        return AESGCM(_key(passphrase, salt)).decrypt(nonce, ciphertext, MAGIC + salt)
    except InvalidTag as exc:
        raise BackupError("Wachtwoordzin onjuist of back-upbestand beschadigd.") from exc


def pack(manifest: dict[str, Any], dump: bytes) -> bytes:
    data = json.dumps(manifest, sort_keys=True).encode()
    return len(data).to_bytes(4, "big") + data + dump


def unpack(plaintext: bytes) -> tuple[dict[str, Any], bytes]:
    size = int.from_bytes(plaintext[:4], "big")
    try:
        manifest = json.loads(plaintext[4 : 4 + size])
    except ValueError as exc:
        raise BackupError("Back-upmanifest onleesbaar.") from exc
    return manifest, plaintext[4 + size :]


def key_fingerprint(settings: Settings) -> str:
    secret = settings.financeos_secret_key.get_secret_value().encode()
    return hmac.new(secret, b"financeos-backup-fingerprint", hashlib.sha256).hexdigest()[:16]


# --- PostgreSQL-hulpmiddelen ----------------------------------------------------------------
def _pg_tool(settings: Settings, name: str) -> str:
    if settings.financeos_pg_bin_dir:
        path = Path(settings.financeos_pg_bin_dir) / name
        if path.exists():
            return str(path)
    found = shutil.which(name)
    if not found:
        raise BackupError(f"{name} niet gevonden (installeer de PostgreSQL-client).")
    return found


def _pg_env(settings: Settings, database: str) -> dict[str, str]:
    # Enkel wat de PostgreSQL-tools (of de docker-wrappers in scripts/pgtools) nodig hebben.
    passthrough = ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_CONFIG")
    return {
        **{k: os.environ[k] for k in passthrough if k in os.environ},
        "PGHOST": settings.postgres_host,
        "PGPORT": str(settings.postgres_port),
        "PGUSER": settings.postgres_user,
        "PGPASSWORD": settings.postgres_password.get_secret_value(),
        "PGDATABASE": database,
    }


def _run(settings: Settings, args: list[str], database: str, stdin: bytes | None = None) -> bytes:
    try:
        result = subprocess.run(  # noqa: S603 – vaste programma's, geen shell
            args,
            input=stdin,
            capture_output=True,
            env=_pg_env(settings, database),
            timeout=DUMP_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise BackupError(f"{Path(args[0]).name} duurde te lang.") from exc
    if result.returncode != 0:
        # stderr kan schemanamen bevatten maar geen gegevens; enkel de eerste regel loggen.
        first = result.stderr.decode(errors="replace").strip().splitlines()[:1]
        logger.warning("%s faalde: %s", Path(args[0]).name, first[0] if first else "?")
        raise BackupError(f"{Path(args[0]).name} faalde (code {result.returncode}).")
    return result.stdout


def _url(settings: Settings, database: str) -> URL:
    return settings.database_url.set(database=database)


def _counts(conn: Any) -> dict[str, int]:
    existing = set(
        conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")).scalars()
    )
    return {
        t: int(conn.execute(text(f'SELECT count(*) FROM "{t}"')).scalar())  # noqa: S608 – vaste namen
        for t in COUNTED_TABLES
        if t in existing
    }


def _revision(conn: Any) -> str | None:
    return conn.execute(text("SELECT version_num FROM alembic_version")).scalar()


# --- Back-up maken --------------------------------------------------------------------------
def backup_dir(settings: Settings | None = None) -> Path:
    return Path((settings or get_settings()).financeos_backup_dir)


def list_backups(settings: Settings | None = None) -> list[BackupFile]:
    directory = backup_dir(settings)
    if not directory.is_dir():
        return []
    files = []
    for path in directory.iterdir():
        if FILENAME.match(path.name) and path.is_file():
            stat = path.stat()
            created = datetime.strptime(path.name[10:25], "%Y%m%d-%H%M%S").replace(tzinfo=UTC)
            files.append(BackupFile(path.name, stat.st_size, created))
    return sorted(files, key=lambda f: f.name, reverse=True)


def create_backup(settings: Settings | None = None, now: datetime | None = None) -> Path:
    settings = settings or get_settings()
    passphrase = _passphrase(settings)
    directory = backup_dir(settings)
    if not directory.is_dir():
        raise BackupError(f"Back-upmap {directory} bestaat niet.")
    now = now or datetime.now(UTC)

    engine = create_engine(_url(settings, settings.postgres_db), isolation_level="REPEATABLE READ")
    try:
        with engine.connect() as conn:
            snapshot = conn.execute(text("SELECT pg_export_snapshot()")).scalar_one()
            manifest = {
                "format": 1,
                "created_at": now.isoformat(),
                "database": settings.postgres_db,
                "revision": _revision(conn),
                "counts": _counts(conn),
                "secret_key_fingerprint": key_fingerprint(settings),
            }
            dump = _run(
                settings,
                [
                    _pg_tool(settings, "pg_dump"),
                    "--format=custom",
                    "--no-owner",
                    "--no-privileges",
                    f"--snapshot={snapshot}",
                ],
                settings.postgres_db,
            )
            conn.rollback()
    finally:
        engine.dispose()

    blob = encrypt(pack(manifest, dump), passphrase)
    name = f"financeos-{now.strftime('%Y%m%d-%H%M%S')}.fosbak"
    target = directory / name
    tmp = directory / f".{name}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(blob)
            fh.flush()
            os.fsync(fh.fileno())
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)
    prune_backups(settings)
    logger.info("Back-up %s gemaakt (%d bytes)", name, len(blob))
    return target


def prune_backups(settings: Settings | None = None) -> int:
    settings = settings or get_settings()
    keep = max(1, settings.financeos_backup_keep)
    removed = 0
    for old in list_backups(settings)[keep:]:
        (backup_dir(settings) / old.name).unlink(missing_ok=True)
        removed += 1
    return removed


def read_backup(path: Path, settings: Settings | None = None) -> tuple[dict[str, Any], bytes]:
    settings = settings or get_settings()
    return unpack(decrypt(path.read_bytes(), _passphrase(settings)))


# --- Herstellen -----------------------------------------------------------------------------
def _admin_engine(settings: Settings):  # type: ignore[no-untyped-def]
    return create_engine(_url(settings, "postgres"), isolation_level="AUTOCOMMIT")


def _drop_database(conn: Any, name: str) -> None:
    conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))


def _restore_into(settings: Settings, database: str, dump: bytes) -> None:
    admin = _admin_engine(settings)
    try:
        with admin.connect() as conn:
            _drop_database(conn, database)
            conn.execute(text(f'CREATE DATABASE "{database}"'))
    finally:
        admin.dispose()
    _run(
        settings,
        [
            _pg_tool(settings, "pg_restore"),
            "--no-owner",
            "--no-privileges",
            "--exit-on-error",
            "--single-transaction",
            f"--dbname={database}",
        ],
        database,
        stdin=dump,
    )
    # De dump bevat geen rechten: die van de app-rol opnieuw zetten (Sprint 11).
    from app.db.rls import apply_grants

    engine = create_engine(_url(settings, database))
    try:
        with engine.begin() as conn:
            apply_grants(conn)
    finally:
        engine.dispose()


def _verify(settings: Settings, database: str, manifest: dict[str, Any]) -> dict[str, int]:
    engine = create_engine(_url(settings, database))
    try:
        with engine.connect() as conn:
            revision = _revision(conn)
            counts = _counts(conn)
    finally:
        engine.dispose()
    if revision != manifest.get("revision"):
        raise BackupError("Hersteltest: schemaversie wijkt af van de back-up.")
    expected = manifest.get("counts", {})
    diff = [t for t in expected if counts.get(t) != expected[t]]
    if diff:
        raise BackupError(f"Hersteltest: aantal rijen wijkt af ({', '.join(sorted(diff))}).")
    return counts


def restore_test(settings: Settings | None = None) -> str:
    """Laatste back-up ontsleutelen, in een tijdelijke database terugzetten en vergelijken."""
    settings = settings or get_settings()
    backups = list_backups(settings)
    if not backups:
        raise BackupError("Er is nog geen back-up om te testen.")
    latest = backups[0]
    manifest, dump = read_backup(backup_dir(settings) / latest.name, settings)
    database = settings.postgres_db + RESTORE_TEST_SUFFIX
    try:
        _restore_into(settings, database, dump)
        counts = _verify(settings, database, manifest)
    finally:
        admin = _admin_engine(settings)
        try:
            with admin.connect() as conn:
                _drop_database(conn, database)
        finally:
            admin.dispose()
    return (
        f"{latest.name} hersteld en gecontroleerd: {counts.get('transactions', 0)} "
        f"verrichting(en), {len(counts)} tabellen identiek"
    )


def restore_backup(path: Path, settings: Settings | None = None) -> str:
    """Back-up terugzetten als hoofddatabase.

    Eerst in een nieuwe database hersteld en gecontroleerd; pas daarna worden de namen
    gewisseld. De vorige database blijft bewaard als ``<naam>_voor_herstel``.
    """
    settings = settings or get_settings()
    manifest, dump = read_backup(path, settings)
    main = settings.postgres_db
    staging = main + "_herstel_nieuw"
    previous = main + "_voor_herstel"
    _restore_into(settings, staging, dump)
    try:
        _verify(settings, staging, manifest)
    except BackupError:
        admin = _admin_engine(settings)
        with admin.connect() as conn:
            _drop_database(conn, staging)
        admin.dispose()
        raise

    from app.db.session import get_engine

    get_engine().dispose()
    admin = _admin_engine(settings)
    try:
        with admin.connect() as conn:
            _drop_database(conn, previous)
            # Nieuwe verbindingen weigeren, bestaande afsluiten, dan de namen wisselen.
            conn.execute(text(f'ALTER DATABASE "{main}" WITH ALLOW_CONNECTIONS false'))
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :name AND pid <> pg_backend_pid()"
                ),
                {"name": main},
            )
            conn.execute(text(f'ALTER DATABASE "{main}" RENAME TO "{previous}"'))
            conn.execute(text(f'ALTER DATABASE "{staging}" RENAME TO "{main}"'))
            conn.execute(text(f'ALTER DATABASE "{previous}" WITH ALLOW_CONNECTIONS true'))
    finally:
        admin.dispose()
    return (
        f"Back-up van {manifest.get('created_at', '?')} hersteld "
        f"({manifest.get('counts', {}).get('transactions', 0)} verrichtingen). "
        f"De vorige database staat in '{previous}'."
    )


def backup_due(last_ok: datetime | None, now: datetime, hours: int) -> bool:
    return last_ok is None or (now - last_ok).total_seconds() >= hours * 3600 - 300
