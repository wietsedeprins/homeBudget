"""Bouwt fictieve KBC-CSV's voor tests. Alle IBAN's zijn voorbeeldnummers, geen echte rekeningen."""

from dataclasses import dataclass
from datetime import date

MAIN = "BE68539007547034"
SAVINGS = "BE43068999999501"
LANDLORD = "BE71096123456769"
EMPLOYER = "BE62510007547061"

HEADER = (
    "Rekeningnummer;Rubrieknaam;Naam;Munt;Afschriftnummer;Datum;Omschrijving;Valuta;Bedrag;"
    "Saldo;credit;debet;rekeningnummer tegenpartij;BIC tegenpartij;Naam tegenpartij;"
    "Adres tegenpartij;gestructureerde mededeling;Vrije mededeling"
)


@dataclass
class Row:
    day: date
    amount: str  # KBC-notatie, bv. "-12,50"
    description: str
    counterparty: str = ""
    counterparty_iban: str = ""
    message: str = ""
    account: str = MAIN
    balance: str = ""


def build(rows: list[Row], account_name: str = "Zichtrekening") -> bytes:
    lines = [HEADER]
    for r in rows:
        d = r.day.strftime("%d/%m/%Y")
        lines.append(
            f"{r.account};{account_name};X;EUR;1;{d};{r.description};{d};{r.amount};{r.balance};;;"
            f"{r.counterparty_iban};;{r.counterparty};;;{r.message}"
        )
    return "\n".join(lines).encode()


def monthly(start: date, count: int, amount: str, description: str, **kw) -> list[Row]:
    rows = []
    for i in range(count):
        m = start.month - 1 + i
        rows.append(
            Row(date(start.year + m // 12, m % 12 + 1, start.day), amount, description, **kw)
        )
    return rows
