"""Tolerante maar strikte parsing van waarden uit bankexports."""

import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

DATE_FORMATS = ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d")

_THOUSANDS_DOT = re.compile(r"^\d{1,3}(\.\d{3})+$")
_THOUSANDS_COMMA = re.compile(r"^\d{1,3}(,\d{3})+\.\d{1,2}$")


class ValueParseError(ValueError):
    pass


def normalize_header(name: str) -> str:
    """'  Rekeningnummer  Tegenpartij ' -> 'rekeningnummer tegenpartij' (zonder accenten)."""
    decomposed = unicodedata.normalize("NFKD", name)
    ascii_only = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", ascii_only.replace("\ufeff", "")).strip().lower()


def parse_date(value: str) -> date:
    raw = value.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise ValueParseError("ongeldige datum")


def parse_amount(value: str) -> Decimal:
    """Parse een bedrag naar een exacte ``Decimal`` met maximaal twee decimalen.

    Ondersteunt ``-1.234,56``, ``1234,56``, ``-12.50``, ``+3,00`` en ``1,234.56``.
    """
    raw = value.strip().replace("\u00a0", "").replace(" ", "").replace("€", "")
    if not raw:
        raise ValueParseError("leeg bedrag")

    sign = ""
    if raw[0] in "+-":
        sign, raw = ("-" if raw[0] == "-" else ""), raw[1:]

    if "," in raw and "." in raw:
        if raw.rfind(",") > raw.rfind("."):
            integer_part, _, _ = raw.rpartition(",")
            if raw.count(",") > 1 or not _THOUSANDS_DOT.match(integer_part):
                raise ValueParseError("ongeldig bedrag")
            raw = raw.replace(".", "").replace(",", ".")
        elif _THOUSANDS_COMMA.match(raw):
            raw = raw.replace(",", "")
        else:
            raise ValueParseError("ongeldig bedrag")
    elif "," in raw:
        if raw.count(",") > 1:
            raise ValueParseError("ongeldig bedrag")
        raw = raw.replace(",", ".")
    elif "." in raw and _THOUSANDS_DOT.match(raw):
        raw = raw.replace(".", "")

    if not re.fullmatch(r"\d+(\.\d+)?", raw):
        raise ValueParseError("ongeldig bedrag")
    try:
        amount = Decimal(sign + raw)
    except InvalidOperation as exc:  # pragma: no cover - door regex al uitgesloten
        raise ValueParseError("ongeldig bedrag") from exc
    if amount.as_tuple().exponent < -2:  # type: ignore[operator]
        raise ValueParseError("bedrag heeft meer dan twee decimalen")
    return amount.quantize(Decimal("0.01"))


def clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = re.sub(r"\s+", " ", value).strip()
    return cleaned or None
