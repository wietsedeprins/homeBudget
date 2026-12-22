"""Gegevensbeheer (Sprint 8): import ongedaan maken, rekening wissen, alles wissen, export.

Alles werkt enkel op de lokale database; er gaat nooit iets naar de bank. Het auditlog bewaart
enkel aantallen, nooit namen, rekeningnummers of bedragen. Versleutelde back-ups in
``data/backups`` blijven bestaan; die beheert de gebruiker zelf.
"""

import csv
import io
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.analytics.engine import process_all
from app.analytics.scope import AccountScope
from app.db.tenant import household_wide
from app.models import (
    Account,
    AuditLog,
    Category,
    Import,
    InsightDismissal,
    Notification,
    RecurringTransaction,
    Report,
    Transaction,
)


@dataclass(frozen=True)
class DeleteResult:
    transactions: int
    accounts: int
    imports: int


def _audit(session: Session, action: str, entity: str, entity_id: int | None, **counts) -> None:
    session.add(AuditLog(action=action, entity=entity, entity_id=entity_id, details=counts))


def _delete_empty_accounts(session: Session, account_ids: set[int]) -> int:
    if not account_ids:
        return 0
    still_used = set(
        session.scalars(
            select(Transaction.account_id).where(Transaction.account_id.in_(account_ids)).distinct()
        )
    )
    empty = account_ids - still_used
    if empty:
        session.execute(delete(Account).where(Account.id.in_(empty)))
    return len(empty)


def _delete_empty_imports(session: Session, import_ids: set[int]) -> int:
    if not import_ids:
        return 0
    still_used = set(
        session.scalars(
            select(Transaction.import_id).where(Transaction.import_id.in_(import_ids)).distinct()
        )
    )
    empty = import_ids - still_used
    if empty:
        session.execute(delete(Import).where(Import.id.in_(empty)))
    return len(empty)


@household_wide
def undo_import(session: Session, import_id: int) -> DeleteResult | None:
    """Verrichtingen van één import verwijderen, en rekeningen die daardoor leeg zijn."""
    record = session.get(Import, import_id)
    if record is None:
        return None
    accounts = set(
        session.scalars(
            select(Transaction.account_id).where(Transaction.import_id == import_id).distinct()
        )
    )
    removed = session.execute(
        delete(Transaction).where(Transaction.import_id == import_id).returning(Transaction.id)
    ).all()
    session.delete(record)
    session.flush()
    accounts_removed = _delete_empty_accounts(session, accounts)
    result = DeleteResult(len(removed), accounts_removed, 1)
    _audit(
        session,
        "import_undone",
        "imports",
        import_id,
        transactions=result.transactions,
        accounts=result.accounts,
    )
    process_all(session)  # categorieën en terugkerende reeksen opnieuw berekenen; commit
    return result


def delete_account(session: Session, account_id: int) -> DeleteResult | None:
    """Rekening met al haar verrichtingen en terugkerende reeksen verwijderen."""
    account = session.get(Account, account_id)
    if account is None:
        return None
    imports = set(
        session.scalars(
            select(Transaction.import_id).where(Transaction.account_id == account_id).distinct()
        )
    )
    removed = session.execute(
        delete(Transaction).where(Transaction.account_id == account_id).returning(Transaction.id)
    ).all()
    session.delete(account)  # terugkerende reeksen: ON DELETE CASCADE
    session.flush()
    imports_removed = _delete_empty_imports(session, imports)
    result = DeleteResult(len(removed), 1, imports_removed)
    _audit(
        session,
        "account_deleted",
        "account",
        account_id,
        transactions=result.transactions,
        imports=result.imports,
    )
    process_all(session)
    return result


@household_wide
def wipe_bank_data(session: Session) -> DeleteResult:
    """Alle bankgegevens wissen. Login, categorieën, regels, budgetten en spaardoelen blijven."""
    transactions = session.scalar(select(func.count()).select_from(Transaction)) or 0
    accounts = session.scalar(select(func.count()).select_from(Account)) or 0
    imports = session.scalar(select(func.count()).select_from(Import)) or 0
    for model in (
        Transaction,
        RecurringTransaction,
        Import,
        Account,
        Report,
        Notification,
        InsightDismissal,
    ):
        session.execute(delete(model))
    _audit(
        session,
        "bank_data_wiped",
        "system",
        None,
        transactions=transactions,
        accounts=accounts,
        imports=imports,
    )
    session.commit()
    return DeleteResult(transactions, accounts, imports)


# --- Export ---------------------------------------------------------------------------------
EXPORT_HEADER = [
    "Datum",
    "Valutadatum",
    "Rekening",
    "Rekeningnummer",
    "Omschrijving",
    "Tegenpartij",
    "Tegenrekening",
    "Gestructureerde mededeling",
    "Vrije mededeling",
    "Bedrag",
    "Munt",
    "Categorie",
    "Terugkerend",
]
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _text(value: str | None) -> str:
    """Tekstcel; formules neutraliseren (CSV-injectie in Excel/Numbers)."""
    text = (value or "").replace("\r", " ").replace("\n", " ")
    return "'" + text if text.startswith(_FORMULA_START) else text


def _amount(value) -> str:
    return f"{value:.2f}".replace(".", ",")


def export_rows(
    session: Session,
    scope: AccountScope | None,
    date_from: date | None,
    date_to: date | None,
) -> Iterator[list[str]]:
    stmt = (
        select(Transaction, Account.name, Account.iban_masked, Category.name)
        .join(Account, Transaction.account_id == Account.id)
        .outerjoin(Category, Transaction.category_id == Category.id)
        .order_by(Transaction.booking_date, Transaction.id)
    )
    if scope is not None:
        stmt = stmt.where(scope.clause())
    if date_from:
        stmt = stmt.where(Transaction.booking_date >= date_from)
    if date_to:
        stmt = stmt.where(Transaction.booking_date <= date_to)
    for tx, account_name, masked, category in session.execute(stmt):
        yield [
            tx.booking_date.strftime("%d/%m/%Y"),
            tx.value_date.strftime("%d/%m/%Y") if tx.value_date else "",
            _text(account_name or masked),
            masked,
            _text(tx.description),
            _text(tx.counterparty),
            tx.counterparty_iban_masked or "",
            _text(tx.structured_reference),
            _text(tx.free_message),
            _amount(tx.amount),
            tx.currency,
            _text(category),
            "ja" if tx.is_recurring else "nee",
        ]


def export_csv(
    session: Session,
    scope: AccountScope | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> tuple[str, int]:
    """CSV met ';' en decimale komma (Excel nl-BE), UTF-8 met BOM. Geeft (inhoud, aantal)."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(EXPORT_HEADER)
    count = 0
    for row in export_rows(session, scope, date_from, date_to):
        writer.writerow(row)
        count += 1
    _audit(session, "export", "transactions", None, rows=count)
    session.commit()
    return "\ufeff" + buffer.getvalue(), count
