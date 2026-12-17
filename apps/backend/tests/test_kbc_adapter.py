"""Tests voor de KBC CSV-adapter. Alle data is fictief."""

from datetime import date
from decimal import Decimal

from app.imports.kbc import KbcCsvAdapter

HEADER = (
    "Rekeningnummer;Rubrieknaam;Naam;Munt;Afschriftnummer;Datum;Omschrijving;Valuta;Bedrag;"
    "Saldo;credit;debet;rekeningnummer tegenpartij;BIC tegenpartij;Naam tegenpartij;"
    "Adres tegenpartij;gestructureerde mededeling;Vrije mededeling"
)
FAKE_IBAN = "BE68539007547034"


def row(
    date_: str = "01/12/2026",
    amount: str = "-10,00",
    balance: str = "",
    desc: str = "TEST",
    iban: str = FAKE_IBAN,
    currency: str = "EUR",
    cp_iban: str = "",
) -> str:
    return (
        f"{iban};Zichtrekening;X;{currency};1;{date_};{desc};{date_};{amount};{balance};;;"
        f"{cp_iban};;;;;"
    )


def parse(*lines: str, encoding: str = "utf-8"):
    return KbcCsvAdapter().parse("\n".join([HEADER, *lines]).encode(encoding))


def test_parses_basic_fixture(kbc_basis: bytes) -> None:
    result = KbcCsvAdapter().parse(kbc_basis)
    assert result.errors == []
    assert result.warnings == []
    assert result.rows_total == 5
    first, salary = result.transactions[0], result.transactions[-1]

    assert first.booking_date == date(2026, 12, 2)
    assert first.amount == Decimal("-123.45")
    assert first.balance_after == Decimal("2519.55")
    assert first.counterparty_iban is None  # kaartbetaling
    assert first.counterparty_name == "SUPERMARKT DEMO"
    assert first.account_name == "Zichtrekening"

    assert salary.amount == Decimal("2500.00")
    assert salary.counterparty_iban == "BE62510007547061"
    assert salary.free_message == "Loon november"
    assert result.transactions[1].structured_reference is None
    assert result.transactions[3].structured_reference == "+++090/9337/55493+++"


def test_amounts_are_decimal(kbc_basis: bytes) -> None:
    result = KbcCsvAdapter().parse(kbc_basis)
    assert all(isinstance(t.amount, Decimal) for t in result.transactions)
    assert sum(t.amount for t in result.transactions) == Decimal("1519.55")


def test_windows_1252_encoding() -> None:
    result = parse(row(desc="CAFÉ DÉMO"), encoding="cp1252")
    assert result.errors == []
    assert result.transactions[0].description == "CAFÉ DÉMO"


def test_utf8_with_bom() -> None:
    data = ("\ufeff" + HEADER + "\n" + row()).encode("utf-8")
    result = KbcCsvAdapter().parse(data)
    assert result.errors == []
    assert len(result.transactions) == 1


def test_comma_delimited_variant() -> None:
    header = "Rekeningnummer,Munt,Datum,Omschrijving,Bedrag"
    data = f'{header}\n{FAKE_IBAN},EUR,01/12/2026,"WINKEL, DEMO","-1.234,56"\n'.encode()
    result = KbcCsvAdapter().parse(data)
    assert result.errors == []
    assert result.transactions[0].amount == Decimal("-1234.56")
    assert result.transactions[0].description == "WINKEL, DEMO"


def test_credit_debet_columns_without_bedrag() -> None:
    header = "Rekeningnummer;Munt;Datum;Omschrijving;credit;debet"
    data = f"{header}\n{FAKE_IBAN};EUR;01/12/2026;A;100,00;\n{FAKE_IBAN};EUR;01/12/2026;B;;-25,10\n"
    result = KbcCsvAdapter().parse(data.encode())
    assert result.errors == []
    assert [t.amount for t in result.transactions] == [Decimal("100.00"), Decimal("-25.10")]


def test_french_headers() -> None:
    header = "Numéro de compte;Devise;Date;Description;Montant"
    data = f"{header}\n{FAKE_IBAN};EUR;01/12/2026;ACHAT;-5,00\n"
    result = KbcCsvAdapter().parse(data.encode())
    assert result.errors == []
    assert result.transactions[0].amount == Decimal("-5.00")


def test_unknown_format_is_rejected() -> None:
    result = KbcCsvAdapter().parse(b"naam;waarde\nfoo;1\n")
    assert result.transactions == []
    assert len(result.errors) == 1
    assert "geen herkende KBC-export" in result.errors[0].message


def test_empty_file() -> None:
    assert KbcCsvAdapter().parse(b"").errors[0].message == "bestand is leeg"
    assert "geen verrichtingen" in parse().errors[0].message


def test_invalid_rows_are_reported_with_row_number_and_without_values() -> None:
    result = parse(
        row(), row(date_="31/02/2026"), row(amount="abc"), row(iban="XX"), row(currency="euro")
    )
    assert len(result.transactions) == 1
    assert [(e.row, e.column) for e in result.errors] == [
        (3, "Datum"),
        (3, "Valuta"),
        (4, "Bedrag"),
        (5, "Rekeningnummer"),
        (6, "Munt"),
    ]
    joined = " ".join(e.message for e in result.errors)
    assert "abc" not in joined and "31/02" not in joined


def test_incomplete_row() -> None:
    result = parse(row(), f"{FAKE_IBAN};Zichtrekening")
    assert result.errors[0].row == 3
    assert result.errors[0].message == "onvolledige rij"


def test_blank_lines_are_ignored() -> None:
    result = parse(row(), "", ";;;;", row())
    assert result.errors == []
    assert result.rows_total == 2


def test_non_iban_counterparty_is_dropped() -> None:
    result = parse(row(cp_iban="4871 04XX XXXX 1234"))
    assert result.transactions[0].counterparty_iban is None


def test_balance_mismatch_gives_warning() -> None:
    result = parse(
        row(amount="-10,00", balance="90,00"),
        row(amount="-10,00", balance="120,00"),
    )
    assert result.errors == []
    assert len(result.warnings) == 1
    assert "saldi sluiten niet aan" in result.warnings[0].message


def test_balance_check_accepts_oldest_first() -> None:
    result = parse(
        row(date_="01/12/2026", amount="-10,00", balance="90,00"),
        row(date_="02/12/2026", amount="-5,00", balance="85,00"),
    )
    assert result.warnings == []


def test_mac_line_endings_cr_only() -> None:
    # Bv. bewaard in Excel/Numbers op de Mac: enkel \r als regeleinde.
    data = "\r".join([HEADER, row(), row(date_="02/12/2026")]).encode()
    result = KbcCsvAdapter().parse(data)
    assert result.errors == [] and len(result.transactions) == 2


def test_windows_line_endings_and_quoted_newline() -> None:
    quoted = row(desc='"TWEE\nREGELS"')
    data = "\r\n".join([HEADER, quoted, row()]).encode()
    result = KbcCsvAdapter().parse(data)
    assert result.errors == [] and result.transactions[0].description.startswith("TWEE")


def test_utf16_from_excel_unicode_text() -> None:
    data = "\n".join([HEADER, row(desc="CAFÉ")]).replace(";", "\t").encode("utf-16")
    result = KbcCsvAdapter().parse(data)
    assert result.errors == [] and result.transactions[0].description == "CAFÉ"


def test_unreadable_csv_is_an_error_not_a_crash() -> None:
    data = "\n".join([HEADER, row(desc='"open aanhalingsteken')]).encode()
    import csv as _csv

    old = _csv.field_size_limit(10)
    try:
        result = KbcCsvAdapter().parse(data)
    finally:
        _csv.field_size_limit(old)
    assert result.transactions == []
    assert result.errors[-1].message == "bestand kon niet als CSV gelezen worden"


def test_glued_rows_are_rejected_not_silently_dropped() -> None:
    # Ontbrekend regeleinde: twee rijen op één regel.
    result = parse(row(), row() + row(date_="02/12/2026", amount="-99,00"))
    assert result.errors[0].row == 3
    assert "meer dan de koptekst" in result.errors[0].message
    assert "99" not in result.errors[0].message


def test_extra_empty_trailing_cells_are_allowed() -> None:
    result = parse(row() + ";;;", row())
    assert result.errors == [] and len(result.transactions) == 2


def test_semicolon_in_description_is_repaired_with_warning() -> None:
    # Puntkomma zonder aanhalingstekens in de omschrijving, met Mac-regeleinden (CR).
    lines = [HEADER, row(desc="BETALING WINKEL; GENT", amount="-12,50"), row()]
    result = KbcCsvAdapter().parse("\r".join(lines).encode())
    assert result.errors == []
    assert [t.description for t in result.transactions] == ["BETALING WINKEL; GENT", "TEST"]
    assert result.transactions[0].amount == Decimal("-12.50")
    (warning,) = result.warnings
    assert warning.row == 2 and warning.column == "Omschrijving"
    assert "GENT" not in warning.message


def test_semicolon_in_free_message_is_repaired() -> None:
    line = row() + "factuur 12; nov"  # laatste kolom = Vrije mededeling
    result = parse(line)
    assert result.errors == []
    assert result.transactions[0].free_message == "factuur 12; nov"
    assert result.warnings[0].column == "Vrije mededeling"


def test_ambiguous_semicolon_between_name_and_address_is_an_error() -> None:
    # Naam tegenpartij en Adres tegenpartij staan naast elkaar: niet eenduidig.
    line = (
        f"{FAKE_IBAN};Zichtrekening;X;EUR;1;01/12/2026;TEST;01/12/2026;-10,00;;;;;;"
        "JAN;EXTRA;STRAAT 1;;"
    )
    result = parse(line)
    assert result.transactions == [] and result.errors[0].row == 2
    assert "meer dan de koptekst" in result.errors[0].message


# Vorm van een echte KBC Touch-export (2026), met fictieve waarden: koptekst met 18 kolommen,
# elke rij 20 cellen (2 kolommen zonder naam achteraan), CR-regeleinden en lege regels.
HEADER_2026 = (
    "Rekeningnummer;Rubrieknaam;Naam;Munt;Afschriftnummer;Datum;Omschrijving;Valuta;Bedrag;"
    "Saldo;Credit;Debet;Rekening tegenpartij;BIC code tegenpartij;Naam tegenpartij;"
    "Adres tegenpartij;gestructureerde mededeling;vrije mededeling"
)
PARTNER = "BE21001234567803"


def row_2026(amount: str = "-25,00", cp_iban: str = "", extra: str = "25,00") -> str:
    return (
        f"{FAKE_IBAN};;FICTIEF PERSOON;EUR;2026001;15/12/2026;BETALING DEMO;15/12/2026;"
        f"{amount};1.000,00;;{amount.lstrip('-')};{cp_iban};;;;;;{extra};"
    )


def test_kbc_2026_export_with_unnamed_trailing_columns() -> None:
    lines = [HEADER_2026, row_2026(), "", row_2026("300,00", cp_iban=PARTNER), ""]
    result = KbcCsvAdapter().parse("\r".join(lines).encode())
    assert result.errors == []
    assert len(result.transactions) == 2
    assert result.transactions[1].counterparty_iban == PARTNER  # "Rekening tegenpartij"
    assert result.transactions[0].amount == Decimal("-25.00")
    unnamed = [w for w in result.warnings if "zonder naam" in w.message]
    assert len(unnamed) == 1 and "2 kolom" in unnamed[0].message


def test_unnamed_columns_plus_one_semicolon_in_text() -> None:
    odd = row_2026().replace("BETALING DEMO", "BETALING; DEMO")
    lines = [HEADER_2026, row_2026(), odd, row_2026(), row_2026()]
    result = KbcCsvAdapter().parse("\n".join(lines).encode())
    assert result.errors == []
    assert result.transactions[1].description == "BETALING; DEMO"
    assert any(w.column == "Omschrijving" for w in result.warnings)


def test_unnamed_columns_only_when_rows_agree() -> None:
    # Eén rij met extra gevulde kolommen tussen gewone rijen blijft een fout.
    glued = row() + "IETS;ANDERS;NOG;MEER;VIJF"
    result = parse(row(), glued, row())
    assert result.errors and result.errors[0].row == 3
