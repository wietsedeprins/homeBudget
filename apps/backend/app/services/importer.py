"""Import van bankbestanden: valideren, normaliseren, dedupliceren en registreren.

Een bestand wordt in zijn geheel geïmporteerd of helemaal niet: bij één ongeldige rij wordt niets
opgeslagen en bevat de importregistratie de fouten. Herimporteren is veilig dankzij deduplicatie.
"""

import hashlib
import logging
from collections import Counter
from pathlib import PurePath

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.analytics.engine import process_all
from app.core.identifiers import iban_hmac
from app.core.masking import mask_iban
from app.core.safe_logging import describe
from app.db.tenant import household_wide
from app.imports.base import BankAdapter, ImportIssue, NormalizedTransaction, ParseResult
from app.models import Account, AuditLog, BankConnection, Import, Transaction

logger = logging.getLogger(__name__)

MAX_STORED_ISSUES = 100
INSERT_BATCH_SIZE = 1000  # PostgreSQL staat max. 65535 parameters per statement toe


def sanitize_filename(filename: str | None) -> str:
    name = PurePath((filename or "").replace("\\", "/")).name.strip()
    return (name or "onbekend.csv")[:255]


def transaction_fingerprint(
    account_key: str, tx: NormalizedTransaction, counterparty_key: str | None, occurrence: int
) -> str:
    """Stabiele vingerafdruk voor bronnen zonder transactiereferentie.

    ``occurrence`` onderscheidt identieke verrichtingen in hetzelfde bestand (bv. twee keer
    hetzelfde bedrag bij dezelfde winkel op dezelfde dag). Afschriftnummer en saldo zitten er
    bewust niet in: die kunnen tussen exports verschillen voor dezelfde verrichting.
    """
    parts = [
        account_key,
        tx.booking_date.isoformat(),
        tx.value_date.isoformat() if tx.value_date else "",
        f"{tx.amount:.2f}",
        tx.currency,
        counterparty_key or "",
        tx.description.casefold(),
        tx.structured_reference or "",
        str(occurrence),
    ]
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


def _issues(issues: list[ImportIssue]) -> list[dict[str, object]]:
    return [i.as_dict() for i in issues[:MAX_STORED_ISSUES]]


def _get_connection(session: Session, adapter: BankAdapter) -> BankConnection:
    connection = session.scalar(
        select(BankConnection).where(BankConnection.provider == adapter.provider)
    )
    if connection is None:
        connection = BankConnection(provider=adapter.provider, display_name=adapter.display_name)
        session.add(connection)
        session.flush()
    return connection


def _get_or_create_account(
    session: Session, connection: BankConnection, tx: NormalizedTransaction, key: str
) -> Account:
    account = session.scalar(select(Account).where(Account.iban_hmac == key))
    if account is None:
        account = Account(
            bank_connection_id=connection.id,
            iban_hmac=key,
            iban_masked=mask_iban(tx.account_iban),
            name=tx.account_name,
            currency=tx.currency,
        )
        session.add(account)
        session.flush()
    elif account.name is None and tx.account_name:
        account.name = tx.account_name
    return account


@household_wide
def import_file(
    session: Session, adapter: BankAdapter, filename: str | None, data: bytes
) -> Import:
    """Importeer één bestand en geef de (al gecommitte) importregistratie terug."""
    filename = sanitize_filename(filename)
    file_sha256 = hashlib.sha256(data).hexdigest()
    connection = _get_connection(session, adapter)
    result = adapter.parse(data)

    record = Import(
        bank_connection_id=connection.id,
        filename=filename,
        file_sha256=file_sha256,
        rows_total=result.rows_total,
        rows_imported=0,
        rows_duplicate=0,
        rows_error=0,
        errors=[],
        warnings=[],
    )

    errors = list(result.errors)
    if not errors:
        # Sprint 12: limiet op het aantal rekeningen van het plan (enkel met abonnementen).
        from app.db.tenant import current_household
        from app.services.billing import account_limit_error

        household_id = current_household(session)
        limit = (
            account_limit_error(
                session, household_id, {iban_hmac(tx.account_iban) for tx in result.transactions}
            )
            if household_id is not None
            else None
        )
        if limit:
            errors.append(ImportIssue(limit))
    if errors:
        record.status = "failed"
        record.rows_error = len({e.row for e in errors if e.row is not None})
        record.errors = _issues(errors)
        record.warnings = _issues(result.warnings)
        session.add(record)
        session.flush()
        _audit(session, record)
        session.commit()
        logger.info("Import %s mislukt: %d fout(en)", record.id, len(errors))
        return record

    record.status = "completed"
    try:
        stored = _store(session, adapter, connection, record, result)
    except Exception as exc:
        session.rollback()
        # De verbinding kan in dezelfde (teruggedraaide) transactie aangemaakt zijn.
        connection = _get_connection(session, adapter)
        failed = Import(
            bank_connection_id=connection.id,
            filename=filename,
            file_sha256=file_sha256,
            status="failed",
            rows_total=result.rows_total,
            rows_imported=0,
            rows_duplicate=0,
            rows_error=0,
            errors=[ImportIssue("interne fout tijdens het opslaan; niets geïmporteerd").as_dict()],
            warnings=[],
        )
        session.add(failed)
        session.flush()
        _audit(session, failed)
        session.commit()
        logger.error("Import mislukt tijdens opslaan (import %s): %s", failed.id, describe(exc))
        raise

    if stored.rows_imported:
        _post_process(session)
    return stored


def _post_process(session: Session) -> None:
    """Categoriseren en terugkerende betalingen herkennen. De import zelf is al gecommit;
    een fout hier maakt die niet ongedaan en kan later opnieuw gestart worden."""
    try:
        process_all(session)
    except Exception as exc:
        session.rollback()
        logger.error("Verwerking na import mislukt (opnieuw te starten): %s", describe(exc))


def _store(
    session: Session,
    adapter: BankAdapter,
    connection: BankConnection,
    record: Import,
    result: ParseResult,
) -> Import:
    warnings = list(result.warnings)
    file_sha256 = record.file_sha256
    already = session.scalar(
        select(Import.id).where(Import.file_sha256 == file_sha256, Import.status == "completed")
    )
    if already is not None:
        warnings.insert(
            0, ImportIssue(f"identiek bestand werd eerder geïmporteerd (import {already})")
        )

    session.add(record)
    session.flush()

    accounts: dict[str, Account] = {}
    occurrences: Counter[tuple[object, ...]] = Counter()
    rows: list[dict[str, object]] = []
    for tx in result.transactions:
        account_key = iban_hmac(tx.account_iban)
        account = accounts.get(account_key) or _get_or_create_account(
            session, connection, tx, account_key
        )
        accounts[account_key] = account
        if tx.currency != account.currency:
            warnings.append(
                ImportIssue("munteenheid verschilt van die van de rekening", row=tx.row_number)
            )

        counterparty_key = iban_hmac(tx.counterparty_iban) if tx.counterparty_iban else None
        base = (
            account_key,
            tx.booking_date,
            tx.value_date,
            tx.amount,
            tx.currency,
            counterparty_key,
            tx.description.casefold(),
            tx.structured_reference,
        )
        occurrences[base] += 1

        rows.append(
            {
                "account_id": account.id,
                "import_id": record.id,
                "external_transaction_id": tx.external_transaction_id,
                "fingerprint": transaction_fingerprint(
                    account_key, tx, counterparty_key, occurrences[base]
                ),
                "booking_date": tx.booking_date,
                "value_date": tx.value_date,
                "description": tx.description,
                "counterparty": tx.counterparty_name,
                "counterparty_iban_hmac": counterparty_key,
                "counterparty_iban_masked": (
                    mask_iban(tx.counterparty_iban) if tx.counterparty_iban else None
                ),
                "structured_reference": tx.structured_reference,
                "free_message": tx.free_message,
                "amount": tx.amount,
                "balance_after": tx.balance_after,
                "currency": tx.currency,
                "transaction_type": "credit" if tx.amount >= 0 else "debit",
                "source": adapter.provider,
            }
        )

    inserted = 0
    for start in range(0, len(rows), INSERT_BATCH_SIZE):
        batch = rows[start : start + INSERT_BATCH_SIZE]
        stmt = insert(Transaction).values(batch).on_conflict_do_nothing().returning(Transaction.id)
        inserted += len(session.execute(stmt).all())

    dates = [tx.booking_date for tx in result.transactions]
    record.period_start = min(dates)
    record.period_end = max(dates)
    record.rows_imported = inserted
    record.rows_duplicate = len(rows) - inserted
    record.warnings = _issues(warnings)
    _audit(session, record)
    session.commit()
    logger.info(
        "Import %s voltooid: %d nieuw, %d dubbel", record.id, inserted, record.rows_duplicate
    )
    return record


def _audit(session: Session, record: Import) -> None:
    session.add(
        AuditLog(
            action="import",
            entity="imports",
            entity_id=record.id,
            details={
                "status": record.status,
                "rows_total": record.rows_total,
                "rows_imported": record.rows_imported,
                "rows_duplicate": record.rows_duplicate,
                "rows_error": record.rows_error,
            },
        )
    )
