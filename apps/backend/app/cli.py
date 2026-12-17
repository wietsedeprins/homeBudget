"""Opdrachtregel: bestanden uit de importmap inlezen.

Voorbeelden (in Docker):
    docker compose exec backend python -m app.cli import /data/imports/kbc-2026-12.csv
    docker compose exec backend python -m app.cli process
    docker compose exec backend python -m app.cli set-password <gebruikersnaam>
    docker compose exec backend python -m app.cli create-token claude
"""

import argparse
import getpass
import sys
from pathlib import Path

from app.analytics.engine import process_all
from app.db.session import _session_factory
from app.imports import ADAPTERS, get_adapter
from app.services.auth import PasswordTooWeakError, set_password
from app.services.importer import import_file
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
    args = parser.parse_args(argv)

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
