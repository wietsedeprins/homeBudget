"""Opdrachtregel: bestanden uit de importmap inlezen.

Voorbeelden (in Docker):
    docker compose exec backend python -m app.cli import /data/imports/kbc-2026-12.csv
    docker compose exec backend python -m app.cli process
    docker compose exec backend python -m app.cli set-password <gebruikersnaam>
    docker compose exec backend python -m app.cli create-token claude
    docker compose exec backend python -m app.cli backup
    docker compose exec -it backend python -m app.cli restore /data/backups/<bestand>.fosbak
    docker compose exec backend python -m app.cli seed-demo   # enkel testomgeving
"""

import argparse
import getpass
import sys
from pathlib import Path

from app.analytics.engine import process_all
from app.db.session import _session_factory
from app.imports import ADAPTERS, get_adapter
from app.services import backup
from app.services.auth import PasswordTooWeakError, set_password
from app.services.demo import DemoNotAllowedError, seed_demo
from app.services.import_scan import scan_imports
from app.services.importer import import_file
from app.services.jobs import run_job
from app.services.tokens import TokenExistsError, create_token, list_tokens, revoke_token


def _set_password(username: str) -> int:
    """Gebruiker aanmaken of wachtwoord resetten; vraagt het wachtwoord interactief."""
    password = getpass.getpass("Nieuw wachtwoord: ")
    if password != getpass.getpass("Herhaal wachtwoord: "):
        print("De wachtwoorden komen niet overeen.", file=sys.stderr)
        return 1
    with _session_factory()() as session:
        try:
            _, created = set_password(session, username, password)
        except PasswordTooWeakError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        session.commit()
    print(
        f"Gebruiker '{username}' aangemaakt."
        if created
        else f"Wachtwoord van '{username}' gewijzigd; bestaande sessies zijn afgemeld."
    )
    return 0


def _tokens(command: str, name: str) -> int:
    with _session_factory()() as session:
        if command == "create-token":
            try:
                value = create_token(session, name)
            except TokenExistsError as exc:
                print(str(exc), file=sys.stderr)
                return 1
            session.commit()
            print(f"API-token '{name}' aangemaakt (enkel lezen, enkel /mcp). Bewaar het nu:")
            print(value)
            print("Het token wordt niet opnieuw getoond. Bewaar het in ~/.financeos/mcp-token")
            print("(chmod 600) of gebruik ./scripts/mcp-setup.sh.")
            return 0
        if command == "revoke-token":
            if not revoke_token(session, name):
                print(f"Geen actief token met de naam '{name}'.", file=sys.stderr)
                return 1
            session.commit()
            print(f"Token '{name}' ingetrokken.")
            return 0
        for t in list_tokens(session):
            state = "ingetrokken" if t.revoked_at else "actief"
            used = t.last_used_at.strftime("%d/%m/%Y %H:%M") if t.last_used_at else "nooit"
            print(f"{t.name}\t{t.prefix}…\t{state}\tlaatst gebruikt: {used}")
        return 0


def _automation(args: argparse.Namespace) -> int:
    """Taken die ook de scheduler uitvoert, handmatig gestart (met registratie in job_runs)."""
    jobs = {
        "scan-imports": ("import_scan", lambda s: scan_imports(s).message()),
        "backup": ("backup", lambda s: f"{backup.create_backup().name} gemaakt"),
        "restore-test": ("restore_test", lambda s: backup.restore_test()),
    }
    if args.command == "maintenance":
        from app.scheduler import maintenance

        with _session_factory()() as session:
            runs = maintenance(session)
        for run in runs:
            print(f"{run.job}: {run.status} – {run.message}")
        if not runs:
            print("Niets te doen.")
        return 1 if any(r.status == "failed" for r in runs) else 0
    if args.command == "report":
        from app.analytics.summaries import parse_month
        from app.services.reports import generate_monthly_report

        try:
            month = parse_month(args.month)
        except ValueError:
            print("Gebruik JJJJ-MM, bv. 2026-11.", file=sys.stderr)
            return 1
        with _session_factory()() as session:
            report = generate_monthly_report(session, month)
            session.commit()
        print(f"{report.title} opgeslagen (id {report.id}).")
        return 0
    job, fn = jobs[args.command]
    with _session_factory()() as session:
        run = run_job(session, job, fn)
    print(f"{run.status}: {run.message}")
    return 0 if run.status == "ok" else 1


def _restore(path: Path, assume_yes: bool, ignore_key: bool) -> int:
    try:
        manifest, _ = backup.read_backup(path)
    except (backup.BackupError, OSError) as exc:
        print(
            str(exc) if isinstance(exc, backup.BackupError) else "Bestand onleesbaar.",
            file=sys.stderr,
        )
        return 1
    counts = manifest.get("counts", {})
    print(
        f"Back-up van {manifest.get('created_at')}, schema {manifest.get('revision')}: "
        f"{counts.get('transactions', 0)} verrichtingen, {counts.get('accounts', 0)} rekeningen."
    )
    from app.core.config import get_settings

    if manifest.get("secret_key_fingerprint") != backup.key_fingerprint(get_settings()):
        print(
            "Let op: FINANCEOS_SECRET_KEY verschilt van die bij de back-up. Nieuwe imports "
            "herkennen bestaande rekeningen dan niet. Zet eerst de oorspronkelijke sleutel.",
            file=sys.stderr,
        )
        if not ignore_key:
            print(
                "Afgebroken (gebruik --ignore-key-mismatch om toch te herstellen).", file=sys.stderr
            )
            return 1
    if not assume_yes:
        print("De huidige database wordt vervangen (de oude blijft bewaard als kopie).")
        if input("Typ HERSTEL om door te gaan: ").strip() != "HERSTEL":
            print("Afgebroken.")
            return 1
    try:
        print(backup.restore_backup(path))
    except backup.BackupError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print("Herstart de backend: docker compose restart backend")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    imp = sub.add_parser("import", help="importeer een of meer bankbestanden")
    imp.add_argument("files", nargs="+", type=Path)
    imp.add_argument("--provider", default="kbc_csv", choices=sorted(ADAPTERS))
    sub.add_parser("process", help="categorieën en terugkerende betalingen herberekenen")
    pw = sub.add_parser("set-password", help="gebruiker aanmaken of wachtwoord resetten")
    pw.add_argument("username")
    ct = sub.add_parser("create-token", help="API-token (enkel lezen) voor de MCP-server")
    ct.add_argument("name")
    rt = sub.add_parser("revoke-token", help="API-token intrekken")
    rt.add_argument("name")
    sub.add_parser("list-tokens", help="API-tokens tonen (zonder waarde)")
    sub.add_parser("scan-imports", help="importmap nu scannen op nieuwe bestanden")
    sub.add_parser("backup", help="nu een versleutelde back-up maken")
    sub.add_parser("restore-test", help="laatste back-up testen in een tijdelijke database")
    sub.add_parser("maintenance", help="geplande controles, rapport, back-up nu uitvoeren")
    rp = sub.add_parser("report", help="maandrapport opslaan of vernieuwen")
    rp.add_argument("month", help="JJJJ-MM")
    rs = sub.add_parser("restore", help="back-up terugzetten (vervangt de database)")
    rs.add_argument("file", type=Path)
    rs.add_argument("--yes", action="store_true", help="niet om bevestiging vragen")
    rs.add_argument("--ignore-key-mismatch", action="store_true")
    sub.add_parser("seed-demo", help="fictieve demogegevens inlezen (enkel testomgeving)")
    args = parser.parse_args(argv)

    if args.command == "seed-demo":
        with _session_factory()() as session:
            try:
                count = seed_demo(session)
            except DemoNotAllowedError as exc:
                print(str(exc), file=sys.stderr)
                return 1
        print(f"{count} fictieve verrichtingen ingelezen (DEMO zichtrekening).")
        return 0

    if args.command in ("scan-imports", "backup", "restore-test", "maintenance", "report"):
        return _automation(args)

    if args.command == "restore":
        return _restore(args.file, args.yes, args.ignore_key_mismatch)

    if args.command in ("create-token", "revoke-token", "list-tokens"):
        return _tokens(args.command, getattr(args, "name", ""))

    if args.command == "set-password":
        return _set_password(args.username)

    if args.command == "process":
        with _session_factory()() as session:
            result = process_all(session)
        print(
            f"{result.categorized_changed} categorie(ën) gewijzigd, "
            f"{result.recurring_found} terugkerende reeks(en)"
        )
        return 0

    adapter = get_adapter(args.provider)
    exit_code = 0
    for path in args.files:
        with _session_factory()() as session:
            record = import_file(session, adapter, path.name, path.read_bytes())
        print(
            f"{path.name}: {record.status} – {record.rows_imported} nieuw, "
            f"{record.rows_duplicate} dubbel, {record.rows_error} rij(en) met fouten"
        )
        for issue in [*record.errors, *record.warnings]:
            row = f"rij {issue['row']}: " if issue.get("row") else ""
            print(f"  - {row}{issue['message']}")
        if record.status != "completed":
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
