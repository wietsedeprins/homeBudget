from datetime import date
from decimal import Decimal

import pytest

from app.imports.kbc.parsing import ValueParseError, normalize_header, parse_amount, parse_date


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("-123,45", "-123.45"),
        ("2.500,00", "2500.00"),
        ("1234,5", "1234.50"),
        ("+3,00", "3.00"),
        ("-12.50", "-12.50"),
        ("1.234", "1234.00"),
        ("1,234.56", "1234.56"),
        ("0", "0.00"),
        (" -1 234,56 € ", "-1234.56"),
    ],
)
def test_parse_amount(raw: str, expected: str) -> None:
    value = parse_amount(raw)
    assert isinstance(value, Decimal)
    assert value == Decimal(expected)


@pytest.mark.parametrize("raw", ["", "abc", "1,2,3", "12,345", "1.2.3,4", "--5", "12,3456"])
def test_parse_amount_rejects(raw: str) -> None:
    with pytest.raises(ValueParseError):
        parse_amount(raw)


@pytest.mark.parametrize("raw", ["02/12/2026", "02-12-2026", "02.12.2026", "2026-12-02"])
def test_parse_date(raw: str) -> None:
    assert parse_date(raw) == date(2026, 12, 2)


@pytest.mark.parametrize("raw", ["", "31/02/2026", "12/2026", "morgen"])
def test_parse_date_rejects(raw: str) -> None:
    with pytest.raises(ValueParseError):
        parse_date(raw)


def test_normalize_header() -> None:
    assert normalize_header("\ufeff Rekeningnummer  Tegenpartij ") == "rekeningnummer tegenpartij"
    assert normalize_header("Communication structurée") == "communication structuree"
