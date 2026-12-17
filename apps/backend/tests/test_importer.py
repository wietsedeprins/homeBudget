"""Import, deduplicatie en importgeschiedenis tegen PostgreSQL. Alle data is fictief."""

from decimal import Decimal

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.imports.kbc import KbcCsvAdapter
from app.models import Account, AuditLog, Import, Transaction
from app.services.accounts import list_accounts
from app.services.importer import import_file, sanitize_filename

pytestmark = pytest.mark.db

ADAPTER = KbcCsvAdapter()
FULL_IBANS = ("BE68539007547034", "BE71096123456769", "BE62510007547061")


def lines(data: bytes) -> list[str]:
    return data.decode().splitlines()


def count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(Transaction)) or 0


def test_import_basic(session: Session, kbc_basis: bytes) -> None:
    record = import_file(session, ADAPTER, "kbc_basis.csv", kbc_basis)
    assert record.status == "completed"
    assert (record.rows_total, record.rows_imported, record.rows_duplicate) == (5, 5, 0)
    assert str(record.period_start) == "2026-11-28"
    assert str(record.period_end) == "2026-12-02"
    assert count(session) == 5

    total = session.scalar(select(func.sum(Transaction.amount)))
    assert total == Decimal("1519.55")
    assert session.scalar(select(func.count()).select_from(AuditLog)) == 1


def test_reimport_same_file_creates_no_duplicates(session: Session, kbc_basis: bytes) -> None:
    import_file(session, ADAPTER, "a.csv", kbc_basis)
    second = import_file(session, ADAPTER, "a.csv", kbc_basis)
    assert (second.rows_imported, second.rows_duplicate) == (0, 5)
    assert "eerder geïmporteerd" in second.warnings[0]["message"]
    assert count(session) == 5


def test_identical_transactions_on_same_day_are_both_kept(
    session: Session, kbc_basis: bytes
) -> None:
    import_file(session, ADAPTER, "a.csv", kbc_basis)
    coffees = session.scalar(
        select(func.count()).where(Transaction.description.like("%KOFFIEBAR%"))
    )
    assert coffees == 2


def test_overlapping_export_only_adds_new_transactions(session: Session, kbc_basis: bytes) -> None:
    header, *rows = lines(kbc_basis)
    # Eerste export: oudste drie verrichtingen.
    import_file(session, ADAPTER, "nov.csv", "\n".join([header, *rows[2:]]).encode())
    assert count(session) == 3
    # Tweede export overlapt (bevat ook de tweede koffie en alles daarna) + één nieuwe rij.
    new = rows[0].replace("02/12/2026", "03/12/2026").replace("SUPERMARKT", "BAKKER")
    new = new.replace("-123,45;2519,55", "-5,00;2514,55")
    record = import_file(session, ADAPTER, "dec.csv", "\n".join([header, new, *rows]).encode())
    assert (record.rows_imported, record.rows_duplicate) == (3, 3)
    assert count(session) == 6


def test_file_with_errors_is_not_imported(session: Session, kbc_basis: bytes) -> None:
    header, *rows = lines(kbc_basis)
    broken = rows[1].replace("01/12/2026", "99/99/2026", 1)
    record = import_file(
        session, ADAPTER, "kapot.csv", "\n".join([header, rows[0], broken]).encode()
    )
    assert record.status == "failed"
    assert record.rows_error == 1
    assert record.errors[0]["row"] == 3
    assert count(session) == 0
    assert session.scalar(select(func.count()).select_from(Import)) == 1


def test_accounts_store_no_full_iban(session: Session, kbc_basis: bytes) -> None:
    import_file(session, ADAPTER, "a.csv", kbc_basis)
    account = session.scalars(select(Account)).one()
    assert account.iban_masked == "BE** **** **** 7034"
    assert account.name == "Zichtrekening"

    dump = session.execute(
        text(
            "SELECT string_agg(t::text, ' ') FROM ("
            " SELECT row_to_json(a)::text AS t FROM accounts a"
            " UNION ALL SELECT row_to_json(x)::text FROM transactions x"
            " UNION ALL SELECT row_to_json(i)::text FROM imports i"
            " UNION ALL SELECT row_to_json(l)::text FROM audit_logs l) s"
        )
    ).scalar()
    for iban in FULL_IBANS:
        assert iban not in dump
        assert iban[-8:] not in dump


def test_last_known_balance(session: Session, kbc_basis: bytes) -> None:
    import_file(session, ADAPTER, "a.csv", kbc_basis)
    (account,) = list_accounts(session)
    assert account.last_balance == Decimal("2519.55")
    assert str(account.last_balance_date) == "2026-12-02"
    assert account.transaction_count == 5


def test_last_known_balance_with_multiple_transactions_on_last_day(
    session: Session, kbc_basis: bytes
) -> None:
    header, *rows = lines(kbc_basis)
    # Enkel de oudere rijen, oudste eerst: laatste dag (01/12) heeft twee koffies.
    import_file(session, ADAPTER, "a.csv", "\n".join([header, *reversed(rows[1:])]).encode())
    (account,) = list_accounts(session)
    assert account.last_balance == Decimal("2643.00")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("../../etc/passwd", "passwd"), ("C:\\Users\\x\\kbc.csv", "kbc.csv"), ("", "onbekend.csv")],
)
def test_sanitize_filename(raw: str, expected: str) -> None:
    assert sanitize_filename(raw) == expected


def test_unexpected_error_rolls_back_and_records_failure(
    session: Session, kbc_basis: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_args, **_kwargs):
        raise RuntimeError("simulated")

    monkeypatch.setattr("app.services.importer.transaction_fingerprint", boom)
    with pytest.raises(RuntimeError):
        import_file(session, ADAPTER, "a.csv", kbc_basis)
    assert count(session) == 0
    assert session.scalar(select(func.count()).select_from(Account)) == 0
    record = session.scalars(select(Import)).one()
    assert record.status == "failed"
    assert "niets geïmporteerd" in record.errors[0]["message"]
