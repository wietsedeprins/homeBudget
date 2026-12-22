"""Gezinnen, gebruikers, sessies, uitnodigingen en API-tokens voor de MCP-server.

Wachtwoorden worden enkel als scrypt-hash bewaard; sessie-, uitnodigings- en API-tokens enkel
als SHA-256-hash. Deze tabellen staan buiten Row Level Security (aanmelden gebeurt vóór het
gezin bekend is); de code filtert er zelf op ``household_id``.
"""

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    String,
    Table,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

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
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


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
