"""Adapter voor CSV-exports uit KBC Touch.

Verwacht formaat (puntkomma, Nederlandse kolomnamen; Franse/Engelse varianten worden herkend):

    Rekeningnummer;Rubrieknaam;Naam;Munt;Afschriftnummer;Datum;Omschrijving;Valuta;Bedrag;
    Saldo;credit;debet;rekeningnummer tegenpartij;BIC tegenpartij;Naam tegenpartij;
    Adres tegenpartij;gestructureerde mededeling;Vrije mededeling

``Valuta`` is hier de valutadatum, ``Munt`` de munteenheid. ``Naam`` (rekeninghouder) en
``Adres tegenpartij`` worden bewust niet overgenomen (dataminimalisatie).
"""

import codecs
import csv
import io
import re
from collections.abc import Iterator

from app.imports.base import ImportIssue, NormalizedTransaction, ParseResult
from app.imports.kbc.parsing import (
    ValueParseError,
    clean_text,
    normalize_header,
    parse_amount,
    parse_date,
)

# Intern veld -> herkende (genormaliseerde) kolomnamen
COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "account_iban": ("rekeningnummer", "numero de compte", "account number", "account"),
    "account_name": ("rubrieknaam", "nom de la rubrique", "heading name"),
    "currency": ("munt", "devise", "currency"),
    "booking_date": ("datum", "date"),
    "description": ("omschrijving", "description"),
    "value_date": ("valuta", "valutadatum", "date valeur", "value date"),
    "amount": ("bedrag", "montant", "amount"),
    "balance": ("saldo", "solde", "balance"),
    "credit": ("credit",),
    "debit": ("debet", "debit"),
    "counterparty_iban": (
        "rekeningnummer tegenpartij",
        "compte contrepartie",
        "numero de compte contrepartie",
        "counterparty account",
    ),
    "counterparty_name": ("naam tegenpartij", "nom contrepartie", "counterparty name"),
    "structured_reference": (
        "gestructureerde mededeling",
        "communication structuree",
        "structured communication",
    ),
    "free_message": ("vrije mededeling", "communication libre", "free communication"),
    "external_transaction_id": ("referentie", "reference", "transactiereferentie"),
}

REQUIRED_FIELDS = ("account_iban", "booking_date", "currency", "description")
_CURRENCY = re.compile(r"^[A-Z]{3}$")
_IBAN = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]{8,30}$")


def decode(data: bytes) -> str:
    """KBC levert afhankelijk van platform UTF-8 (met BOM) of Windows-1252. Een bestand dat in
    Excel opnieuw bewaard werd als "Unicode-tekst" is UTF-16 (met BOM)."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="strict")


def _detect_delimiter(header_line: str) -> str:
    counts = {d: header_line.count(d) for d in (";", ",", "\t")}
    return max(counts, key=lambda d: counts[d])


def _map_columns(headers: list[str]) -> dict[str, int]:
    normalized = [normalize_header(h) for h in headers]
    mapping: dict[str, int] = {}
    for field_name, aliases in COLUMN_ALIASES.items():
        for idx, header in enumerate(normalized):
            if header in aliases:
                mapping[field_name] = idx
                break
    return mapping


class KbcCsvAdapter:
    provider = "kbc_csv"
    display_name = "KBC (CSV-export)"

    def parse(self, data: bytes) -> ParseResult:
        result = ParseResult()
        try:
            text = decode(data)
        except UnicodeDecodeError:
            result.errors.append(
                ImportIssue("bestand is geen geldige tekst (UTF-8 of Windows-1252)")
            )
            return result

        lines = text.splitlines()
        if not lines or not lines[0].strip():
            result.errors.append(ImportIssue("bestand is leeg"))
            return result

        delimiter = _detect_delimiter(lines[0])
        # newline="": de csv-module herkent zelf \n, \r\n en \r (oude Mac-regeleinden,
        # bv. na bewaren in Excel/Numbers op de Mac).
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, quotechar='"')
        try:
            return self._read(reader, result)
        except csv.Error:
            # Nooit een interne fout: een onleesbaar bestand wordt een gewone importfout.
            result.transactions.clear()
            result.errors.append(ImportIssue("bestand kon niet als CSV gelezen worden"))
            return result

    def _read(self, reader: Iterator[list[str]], result: ParseResult) -> ParseResult:
        headers = next(reader)
        columns = _map_columns(headers)

        missing = [f for f in REQUIRED_FIELDS if f not in columns]
        if "amount" not in columns and not {"credit", "debit"} <= columns.keys():
            missing.append("amount")
        if missing:
            result.errors.append(
                ImportIssue(
                    "geen herkende KBC-export: ontbrekende kolom(men) "
                    + ", ".join(COLUMN_ALIASES[m][0] for m in missing)
                )
            )
            return result

        for row_number, row in enumerate(reader, start=2):
            if not any(cell.strip() for cell in row):
                continue
            result.rows_total += 1
            parsed = self._parse_row(row, row_number, columns, headers, result)
            if parsed is not None:
                result.transactions.append(parsed)

        if result.rows_total == 0 and not result.errors:
            result.errors.append(ImportIssue("bestand bevat geen verrichtingen"))
        if not result.errors:
            result.warnings.extend(check_running_balances(result.transactions))
        return result

    def _parse_row(
        self,
        row: list[str],
        row_number: int,
        columns: dict[str, int],
        headers: list[str],
        result: ParseResult,
    ) -> NormalizedTransaction | None:
        def cell(field_name: str) -> str:
            idx = columns.get(field_name)
            if idx is None or idx >= len(row):
                return ""
            return row[idx].strip()

        def fail(field_name: str, message: str) -> None:
            column = headers[columns[field_name]].strip() if field_name in columns else field_name
            result.errors.append(ImportIssue(message, row=row_number, column=column))

        needed = [f for f in (*REQUIRED_FIELDS, "amount", "credit", "debit") if f in columns]
        if len(row) <= max(columns[f] for f in needed):
            result.errors.append(ImportIssue("onvolledige rij", row=row_number))
            return None
        if any(extra.strip() for extra in row[len(headers) :]):
            # Bv. twee rijen op één regel door een ontbrekend regeleinde: nooit stil inlezen.
            result.errors.append(
                ImportIssue(
                    "rij heeft meer kolommen dan de koptekst (ontbrekend regeleinde?)",
                    row=row_number,
                )
            )
            return None

        errors_before = len(result.errors)

        account_iban = re.sub(r"\s+", "", cell("account_iban")).upper()
        if not _IBAN.match(account_iban):
            fail("account_iban", "ongeldig rekeningnummer")

        currency = cell("currency").upper()
        if not _CURRENCY.match(currency):
            fail("currency", "ongeldige munteenheid")

        booking_date = value_date = None
        try:
            booking_date = parse_date(cell("booking_date"))
        except ValueParseError as exc:
            fail("booking_date", str(exc))
        if cell("value_date"):
            try:
                value_date = parse_date(cell("value_date"))
            except ValueParseError as exc:
                fail("value_date", str(exc))

        amount = None
        try:
            if "amount" in columns:
                amount = parse_amount(cell("amount"))
            else:
                credit = parse_amount(cell("credit")) if cell("credit") else 0
                debit = parse_amount(cell("debit")) if cell("debit") else 0
                amount = credit - abs(debit)
        except ValueParseError as exc:
            fail("amount" if "amount" in columns else "credit", str(exc))

        balance = None
        if cell("balance"):
            try:
                balance = parse_amount(cell("balance"))
            except ValueParseError as exc:
                fail("balance", str(exc))

        counterparty_iban = re.sub(r"\s+", "", cell("counterparty_iban")).upper() or None
        if counterparty_iban and not _IBAN.match(counterparty_iban):
            # Niet-IBAN tegenrekeningen (bv. kaartbetalingen) zijn normaal: niet bewaren.
            counterparty_iban = None

        if len(result.errors) > errors_before:
            return None
        assert booking_date is not None and amount is not None  # noqa: S101 - door checks hierboven

        return NormalizedTransaction(
            row_number=row_number,
            account_iban=account_iban,
            account_name=clean_text(cell("account_name")),
            booking_date=booking_date,
            value_date=value_date,
            amount=amount,
            currency=currency,
            description=clean_text(cell("description")) or "",
            balance_after=balance,
            counterparty_name=clean_text(cell("counterparty_name")),
            counterparty_iban=counterparty_iban,
            structured_reference=clean_text(cell("structured_reference")),
            free_message=clean_text(cell("free_message")),
            external_transaction_id=clean_text(cell("external_transaction_id")),
        )


def check_running_balances(transactions: list[NormalizedTransaction]) -> list[ImportIssue]:
    """Controleer per rekening of saldo_vorige + bedrag == saldo, in bestandsvolgorde.

    KBC exporteert meestal nieuwste eerst; beide richtingen worden aanvaard. Een afwijking is
    een waarschuwing (geen fout): de export kan gefilterd zijn.
    """
    by_account: dict[str, list[NormalizedTransaction]] = {}
    for tx in transactions:
        if tx.balance_after is not None:
            by_account.setdefault(tx.account_iban, []).append(tx)

    warnings: list[ImportIssue] = []
    for txs in by_account.values():
        if len(txs) < 2:
            continue
        ascending = all(
            prev.balance_after + cur.amount == cur.balance_after  # type: ignore[operator]
            for prev, cur in zip(txs, txs[1:], strict=False)
        )
        descending = all(
            cur.balance_after + prev.amount == prev.balance_after  # type: ignore[operator]
            for prev, cur in zip(txs, txs[1:], strict=False)
        )
        if not (ascending or descending):
            warnings.append(
                ImportIssue(
                    "saldi sluiten niet aan op de bedragen (gefilterde of onvolledige export?)",
                    row=txs[0].row_number,
                )
            )
    return warnings
