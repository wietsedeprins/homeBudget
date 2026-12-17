"""Bedragen en datums in nl-BE-notatie voor teksten (inzichten, rapporten)."""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
SYMBOLS = {"EUR": "€", "USD": "$", "GBP": "£"}

MONTHS_NL = [
    "januari", "februari", "maart", "april", "mei", "juni",
    "juli", "augustus", "september", "oktober", "november", "december",
]  # fmt: skip


def money(value: Decimal, currency: str = "EUR") -> str:
    """Decimal('-1234.5') -> '-€ 1.234,50'."""
    q = value.quantize(CENT, rounding=ROUND_HALF_UP)
    sign = "-" if q < 0 else ""
    whole, _, fraction = f"{abs(q):.2f}".partition(".")
    grouped = f"{int(whole):,}".replace(",", ".")
    return f"{sign}{SYMBOLS.get(currency, currency)} {grouped},{fraction}"


def month_name(month: date) -> str:
    return f"{MONTHS_NL[month.month - 1]} {month.year}"
