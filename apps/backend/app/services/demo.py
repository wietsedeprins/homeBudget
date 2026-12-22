"""Fictieve demogegevens voor een testomgeving (nooit in productie).

Er wordt een synthetische KBC-export gebouwd en via de gewone importflow ingelezen, zodat de
testomgeving dezelfde code doorloopt als echte imports. Alle rekeningnummers zijn
voorbeeldnummers; rekeningnamen en de bestandsnaam zeggen duidelijk dat het om fictieve
gegevens gaat.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.engine import process_all
from app.core.config import get_settings
from app.imports import get_adapter
from app.models import Transaction
from app.services.importer import import_file

DEMO_FILENAME = "demo-fictieve-gegevens.csv"
CHECKING = "BE68539007547034"  # voorbeeld-IBAN
SAVINGS = "BE43068999999501"  # voorbeeld-IBAN
LANDLORD = "BE71096123456769"  # voorbeeld-IBAN
EMPLOYER = "BE62510007547061"  # voorbeeld-IBAN

HEADER = (
    "Rekeningnummer;Rubrieknaam;Naam;Munt;Afschriftnummer;Datum;Omschrijving;Valuta;Bedrag;"
    "Saldo;credit;debet;rekeningnummer tegenpartij;BIC tegenpartij;Naam tegenpartij;"
    "Adres tegenpartij;gestructureerde mededeling;Vrije mededeling"
)


class DemoNotAllowedError(Exception):
    """Demogegevens horen niet in productie of in een database met echte gegevens."""


@dataclass(frozen=True)
class _Entry:
    day: int
    amount: Decimal
    description: str
    counterparty: str
    counterparty_iban: str = ""


# Vaste maandelijkse patronen (fictief). Kleine variatie per maand via de maandindex.
_MONTHLY: list[_Entry] = [
    _Entry(1, Decimal("2850.00"), "STORTING LOON", "Voorbeeldbedrijf NV", EMPLOYER),
    _Entry(2, Decimal("-950.00"), "HUUR APPARTEMENT", "Verhuurder Voorbeeld", LANDLORD),
    _Entry(5, Decimal("-89.40"), "DOMICILIERING ENERGIE", "Energieleverancier Demo"),
    _Entry(8, Decimal("-15.99"), "DOMICILIERING STREAMING", "Streamingdienst Demo"),
    _Entry(10, Decimal("-35.00"), "DOMICILIERING GSM", "Telecom Demo"),
    _Entry(15, Decimal("-250.00"), "OVERSCHRIJVING SPAREN", "Eigen spaarrekening", SAVINGS),
    _Entry(20, Decimal("-42.50"), "DOMICILIERING VERZEKERING", "Verzekeraar Demo"),
]
_GROCERIES = ["Supermarkt Demo", "Buurtwinkel Demo", "Bakkerij Demo"]


def _months(today: date, count: int) -> list[tuple[int, int]]:
    out = []
    y, m = today.year, today.month
    for _ in range(count):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        out.append((y, m))
    return list(reversed(out))


def _fmt(value: Decimal) -> str:
    return f"{value:.2f}".replace(".", ",")


def build_demo_csv(today: date, months: int = 12) -> bytes:
    """Fictieve KBC-export met `months` volledige maanden vóór `today`."""
    rows: list[tuple[date, Decimal, str, str, str]] = []
    for index, (y, m) in enumerate(_months(today, months)):
        for e in _MONTHLY:
            rows.append(
                (date(y, m, e.day), e.amount, e.description, e.counterparty, e.counterparty_iban)
            )
        for week, shop in enumerate(_GROCERIES * 2):
            amount = -(Decimal("38.20") + Decimal(index % 4) * Decimal("4.35") + week)
            rows.append((date(y, m, 3 + week * 4), amount, "BETALING BANCONTACT", shop, ""))
        if m in (7, 12):
            rows.append(
                (date(y, m, 25), Decimal("-420.00"), "BETALING REIS", "Reisbureau Demo", "")
            )
    rows.sort(key=lambda r: r[0])

    balance = Decimal("1500.00")
    lines = [HEADER]
    for day, amount, description, counterparty, iban in rows:
        balance += amount
        d = day.strftime("%d/%m/%Y")
        lines.append(
            f"{CHECKING};DEMO zichtrekening (fictief);Demo Gebruiker;EUR;1;{d};{description};{d};"
            f"{_fmt(amount)};{_fmt(balance)};;;{iban};;{counterparty};;;"
        )
    return ("\n".join(lines) + "\n").encode("utf-8")


def seed_demo(session: Session, today: date | None = None) -> int:
    """Lees de demo-export in. Enkel buiten productie en in een lege database."""
    if get_settings().financeos_env == "production":
        raise DemoNotAllowedError("Demogegevens zijn niet toegestaan in productie.")
    if session.scalar(select(func.count()).select_from(Transaction)):
        raise DemoNotAllowedError(
            "De database bevat al verrichtingen; demogegevens enkel in een lege testdatabase."
        )
    record = import_file(
        session, get_adapter("kbc_csv"), DEMO_FILENAME, build_demo_csv(today or date.today())
    )
    if record.status != "completed":
        raise DemoNotAllowedError("De demo-import is mislukt; zie de importgeschiedenis.")
    process_all(session)
    session.commit()
    return record.rows_imported
