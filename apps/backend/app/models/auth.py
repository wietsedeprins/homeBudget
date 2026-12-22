"""Gezinnen, gebruikers, sessies, uitnodigingen en API-tokens voor de MCP-server.

Wachtwoorden worden enkel als scrypt-hash bewaard; sessie-, uitnodigings- en API-tokens enkel
als SHA-256-hash. Deze tabellen staan buiten Row Level Security (aanmelden gebeurt vóór het
gezin bekend is); de code filtert er zelf op ``household_id``.
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    String,
    Table,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Money

ROLES = ("admin", "member")


class Household(Base):
    """Een gezin (tenant). Alle gegevens horen bij precies één gezin."""

    __tablename__ = "households"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    """Gebruiker van één gezin. ``admin`` beheert het gezin (uitnodigen, rollen, gegevens
    wissen); ``member_id`` koppelt de gebruiker aan een gezinslid (eigenaar van rekeningen)."""

    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('admin', 'member')", name="role_valid"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(
        ForeignKey("households.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(10), server_default="member")
    member_id: Mapped[int | None] = mapped_column(
        ForeignKey("household_members.id", ondelete="SET NULL"), unique=True
    )
    username: Mapped[str] = mapped_column(String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    # Sprint 12: e-mail (kleine letters) en tweestapsverificatie. Het TOTP-geheim staat enkel
    # versleuteld (AES-GCM met een sleutel afgeleid van FINANCEOS_SECRET_KEY); herstelcodes
    # enkel als hash.
    email: Mapped[str | None] = mapped_column(String(254), unique=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    totp_secret: Mapped[str | None] = mapped_column(String(200))
    totp_enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger)
    recovery_codes: Mapped[list[str] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def two_factor_enabled(self) -> bool:
        return self.totp_enabled_at is not None


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class ApiToken(Base):
    """Token voor de MCP-server. Enkel leesrechten op ``/mcp/*``; enkel de hash wordt bewaard."""

    __tablename__ = "api_tokens"
    __table_args__ = (
        UniqueConstraint("household_id", "name", name="uq_api_tokens_household_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id", ondelete="CASCADE"))
    # Claude ziet wat deze gebruiker ziet (privé-rekeningen van anderen niet).
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(50))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    # Eerste tekens van het token, om het te herkennen zonder het te bewaren.
    prefix: Mapped[str] = mapped_column(String(12))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Invitation(Base):
    """Eenmalige uitnodiging om lid te worden van een gezin (enkel de hash wordt bewaard)."""

    __tablename__ = "invitations"
    __table_args__ = (CheckConstraint("role IN ('admin', 'member')", name="role_valid"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(
        ForeignKey("households.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    role: Mapped[str] = mapped_column(String(10))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# Standaardcategorieën en -regels voor een nieuw gezin (migratie 0010; enkel lezen).
category_templates = Table(
    "category_templates",
    Base.metadata,
    Column("name", String(60)),
    Column("kind", String(10)),
    Column("color", String(7)),
)
rule_templates = Table(
    "rule_templates",
    Base.metadata,
    Column("category", String(60)),
    Column("field", String(20)),
    Column("match_type", String(15)),
    Column("pattern", String(200)),
    Column("amount_sign", String(10)),
)


TOKEN_PURPOSES = ("verify_email", "reset_password", "totp_login")


class AuthToken(Base):
    """Eenmalig token per e-mail of aanmeldstap (enkel de hash wordt bewaard)."""

    __tablename__ = "auth_tokens"
    __table_args__ = (
        CheckConstraint(
            "purpose IN ('verify_email', 'reset_password', 'totp_login')", name="purpose_valid"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    attempts: Mapped[int] = mapped_column(server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Plan(Base):
    """Abonnementsformule. ``max_accounts`` leeg = onbeperkt; prijs per maand, exact decimaal."""

    __tablename__ = "plans"

    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    price_month: Mapped[Money]
    currency: Mapped[str] = mapped_column(String(3), server_default="EUR")
    max_users: Mapped[int]
    max_accounts: Mapped[int | None]
    is_public: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    sort_order: Mapped[int] = mapped_column(server_default=text("0"))


SUBSCRIPTION_STATUSES = ("trialing", "active", "past_due", "canceled", "expired")


class Subscription(Base):
    """Abonnement van een gezin (RLS). Betaalgegevens staan enkel bij Mollie; hier enkel id's
    en status."""

    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('trialing', 'active', 'past_due', 'canceled', 'expired')",
            name="status_valid",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(
        ForeignKey("households.id", ondelete="CASCADE"),
        unique=True,
        server_default=text("app_current_household()"),
    )
    plan_code: Mapped[str] = mapped_column(ForeignKey("plans.code"))
    status: Mapped[str] = mapped_column(String(10))
    trial_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pending_plan_code: Mapped[str | None] = mapped_column(ForeignKey("plans.code"))
    mollie_customer_id: Mapped[str | None] = mapped_column(String(40), unique=True)
    mollie_subscription_id: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class BillingEvent(Base):
    """Logboek van betalingen (Mollie-id, status, bedrag; RLS); nooit kaart- of
    rekeninggegevens."""

    __tablename__ = "billing_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(
        ForeignKey("households.id", ondelete="CASCADE"),
        index=True,
        server_default=text("app_current_household()"),
    )
    provider_ref: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(20))  # first | recurring
    status: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Money]
    currency: Mapped[str] = mapped_column(String(3))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
