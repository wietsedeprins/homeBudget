"""Bankgegevens: bronnen, rekeningen, imports en genormaliseerde transacties."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Money, TenantMixin


class BankConnection(TenantMixin, Base):
    """Een gegevensbron, bv. ``kbc_csv`` of later een PSD2-provider."""

    __tablename__ = "bank_connections"
    __table_args__ = (
        UniqueConstraint("household_id", "provider", name="uq_bank_connections_household_provider"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(50))
    display_name: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


ACCOUNT_KINDS = ("checking", "savings", "joint", "other")
VISIBILITIES = ("shared", "private")


class Account(TenantMixin, Base):
    """Bankrekening. Het IBAN wordt enkel als HMAC en gemaskeerd bewaard.

    ``kind`` groepeert rekeningen (zicht, spaar, gezamenlijk, andere). Een verborgen rekening
    (``is_hidden``) telt niet mee in overzichten, budgetten, inzichten, besparingen en de
    MCP-tools; haar verrichtingen blijven bewaard en zichtbaar bij Transacties.
    ``low_balance_threshold``: de cashflowvoorspelling waarschuwt wanneer het verwachte saldo
    daaronder zakt (leeg = € 0).
    ``visibility`` (Sprint 11): ``shared`` = het hele gezin ziet alles; ``private`` = enkel de
    gebruiker die aan ``owner_member_id`` gekoppeld is ziet de details, de anderen enkel
    aggregaten (gezinsoverzicht).
    """

    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint("kind IN ('checking', 'savings', 'joint', 'other')", name="kind_valid"),
        CheckConstraint("visibility IN ('shared', 'private')", name="visibility_valid"),
        UniqueConstraint("household_id", "iban_hmac", name="uq_accounts_household_iban_hmac"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    bank_connection_id: Mapped[int] = mapped_column(ForeignKey("bank_connections.id"))
    iban_hmac: Mapped[str] = mapped_column(String(64))
    iban_masked: Mapped[str] = mapped_column(String(34))
    name: Mapped[str | None] = mapped_column(String(100))
    currency: Mapped[str] = mapped_column(String(3))
    kind: Mapped[str] = mapped_column(String(10), server_default="checking")
    is_hidden: Mapped[bool] = mapped_column(server_default=text("false"))
    low_balance_threshold: Mapped[Money | None]
    # Gezin (Sprint 8): eigenaar; rekeningen van de soort "joint" horen bij het gezin samen.
    owner_member_id: Mapped[int | None] = mapped_column(
        ForeignKey("household_members.id", ondelete="SET NULL")
    )
    visibility: Mapped[str] = mapped_column(String(10), server_default="shared")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    bank_connection: Mapped[BankConnection] = relationship()


class Import(TenantMixin, Base):
    """Eén importpoging van een bestand, ook als die mislukte."""

    __tablename__ = "imports"
    __table_args__ = (CheckConstraint("status IN ('completed', 'failed')", name="status_valid"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    bank_connection_id: Mapped[int] = mapped_column(ForeignKey("bank_connections.id"))
    filename: Mapped[str] = mapped_column(String(255))
    file_sha256: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(20))
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date)
    rows_total: Mapped[int] = mapped_column(server_default=text("0"))
    rows_imported: Mapped[int] = mapped_column(server_default=text("0"))
    rows_duplicate: Mapped[int] = mapped_column(server_default=text("0"))
    rows_error: Mapped[int] = mapped_column(server_default=text("0"))
    errors: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'"))
    warnings: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Transaction(TenantMixin, Base):
    """Genormaliseerde bankverrichting. ``amount`` is negatief voor uitgaven."""

    __tablename__ = "transactions"
    __table_args__ = (
        UniqueConstraint("account_id", "fingerprint", name="uq_transactions_account_fingerprint"),
        Index(
            "uq_transactions_account_external_id",
            "account_id",
            "external_transaction_id",
            unique=True,
            postgresql_where=text("external_transaction_id IS NOT NULL"),
        ),
        Index("ix_transactions_account_booking_date", "account_id", "booking_date"),
        CheckConstraint("transaction_type IN ('credit', 'debit')", name="type_valid"),
        CheckConstraint(
            "category_source IS NULL OR category_source IN ('rule', 'manual', 'internal')",
            name="category_source_valid",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    import_id: Mapped[int] = mapped_column(ForeignKey("imports.id"))
    external_transaction_id: Mapped[str | None] = mapped_column(String(100))
    fingerprint: Mapped[str] = mapped_column(String(64))
    booking_date: Mapped[date] = mapped_column(Date)
    value_date: Mapped[date | None] = mapped_column(Date)
    description: Mapped[str] = mapped_column(Text, server_default="")
    counterparty: Mapped[str | None] = mapped_column(String(255))
    counterparty_iban_hmac: Mapped[str | None] = mapped_column(String(64), index=True)
    counterparty_iban_masked: Mapped[str | None] = mapped_column(String(34))
    structured_reference: Mapped[str | None] = mapped_column(String(50))
    free_message: Mapped[str | None] = mapped_column(Text)
    amount: Mapped[Money]
    balance_after: Mapped[Money | None]
    currency: Mapped[str] = mapped_column(String(3))
    transaction_type: Mapped[str] = mapped_column(String(10))
    source: Mapped[str] = mapped_column(String(50))
    # Finance Engine (Sprint 2)
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), index=True
    )
    # 'manual' wordt nooit door regels overschreven; 'rule' en 'internal' wel.
    category_source: Mapped[str | None] = mapped_column(String(10))
    rule_id: Mapped[int | None] = mapped_column(
        ForeignKey("categorization_rules.id", ondelete="SET NULL")
    )
    is_recurring: Mapped[bool] = mapped_column(server_default=text("false"))
    recurring_id: Mapped[int | None] = mapped_column(
        ForeignKey("recurring_transactions.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    account: Mapped[Account] = relationship()


class AuditLog(Base):
    """Belangrijke handelingen. Bevat nooit volledige rekeningnummers of transactiedetails.

    ``household_id`` komt uit de sessie; systeemregels zonder gezin zijn voor de app onzichtbaar.
    """

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int | None] = mapped_column(
        ForeignKey("households.id", ondelete="CASCADE"),
        index=True,
        server_default=text("app_current_household()"),
    )
    action: Mapped[str] = mapped_column(String(50))
    entity: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[int | None]
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
