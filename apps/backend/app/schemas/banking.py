"""API-schema's. Bedragen zijn ``Decimal`` en worden als string geserialiseerd (nooit float)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ImportIssueOut(BaseModel):
    row: int | None
    column: str | None
    message: str


class ImportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    status: Literal["completed", "failed"]
    period_start: date | None
    period_end: date | None
    rows_total: int
    rows_imported: int
    rows_duplicate: int
    rows_error: int
    errors: list[ImportIssueOut]
    warnings: list[ImportIssueOut]
    created_at: datetime


AccountKind = Literal["checking", "savings", "joint", "other"]


class AccountOut(BaseModel):
    id: int
    name: str | None
    iban_masked: str
    currency: str
    kind: AccountKind
    is_hidden: bool
    low_balance_threshold: Decimal | None
    owner_member_id: int | None
    # shared = hele gezin ziet de details; private = enkel de gebruiker van het gezinslid.
    visibility: Literal["shared", "private"]
    provider: str
    transaction_count: int
    last_balance: Decimal | None
    last_balance_date: date | None


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    booking_date: date
    value_date: date | None
    description: str
    counterparty: str | None
    counterparty_iban_masked: str | None
    structured_reference: str | None
    free_message: str | None
    amount: Decimal
    balance_after: Decimal | None
    currency: str
    transaction_type: Literal["credit", "debit"]
    source: str
    import_id: int
    category_id: int | None
    category_source: Literal["rule", "manual", "internal"] | None
    is_recurring: bool
    recurring_id: int | None


class TransactionPage(BaseModel):
    items: list[TransactionOut]
    total: int
    limit: int
    offset: int


class AccountUpdate(BaseModel):
    """Lokale instellingen van een rekening; verandert niets bij de bank."""

    name: str | None = Field(default=None, max_length=100)
    kind: AccountKind | None = None
    is_hidden: bool | None = None
    # null = standaard (€ 0). Negatief mag, bv. bij een kredietlijn.
    low_balance_threshold: Decimal | None = Field(
        default=None, ge=-1_000_000, le=1_000_000, decimal_places=2
    )
    # Gezinslid (null = niet toegewezen). Gezamenlijke rekeningen horen bij het gezin samen.
    owner_member_id: int | None = None
    # Enkel de gebruiker die aan het gezinslid-eigenaar gekoppeld is, mag dit wijzigen.
    visibility: Literal["shared", "private"] | None = None

    @field_validator("name")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = " ".join(value.split())
        return value or None
