"""Provider-onafhankelijk importcontract.

Elke bron (KBC CSV, later PSD2-providers of andere banken) implementeert ``BankAdapter`` en
levert ``NormalizedTransaction``-objecten. De rest van de applicatie kent alleen dit model.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class NormalizedTransaction:
    """Eén verrichting in het interne formaat. Bevat nog volledige IBAN's: niet loggen."""

    row_number: int
    account_iban: str
    account_name: str | None
    booking_date: date
    value_date: date | None
    amount: Decimal
    currency: str
    description: str
    balance_after: Decimal | None = None
    counterparty_name: str | None = None
    counterparty_iban: str | None = None
    structured_reference: str | None = None
    free_message: str | None = None
    external_transaction_id: str | None = None


@dataclass(frozen=True)
class ImportIssue:
    """Fout of waarschuwing. ``message`` bevat nooit rekeningnummers of bedragen."""

    message: str
    row: int | None = None
    column: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {"row": self.row, "column": self.column, "message": self.message}


@dataclass
class ParseResult:
    transactions: list[NormalizedTransaction] = field(default_factory=list)
    errors: list[ImportIssue] = field(default_factory=list)
    warnings: list[ImportIssue] = field(default_factory=list)
    rows_total: int = 0


class BankAdapter(Protocol):
    provider: str
    display_name: str

    def parse(self, data: bytes) -> ParseResult: ...
