"""Gezin (Sprint 8): gezinsleden, hun rekeningnummers en de verdeling van gezamenlijke kosten.

Een rekening hoort bij één gezinslid (``accounts.owner_member_id``) of, als ze van de soort
``joint`` is, bij het gezin samen. Extra rekeningnummers van een gezinslid (bv. een rekening bij
een andere bank die niet geïmporteerd wordt) worden enkel als HMAC en gemaskeerd bewaard; ze
dienen om stortingen op de gezamenlijke rekening aan dat gezinslid toe te wijzen.
"""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Money

SPLIT_MODES = ("equal", "fixed", "income")


class HouseholdMember(Base):
    __tablename__ = "household_members"
    __table_args__ = (
        CheckConstraint(
            "split_percent IS NULL OR (split_percent >= 0 AND split_percent <= 100)",
            name="split_percent_range",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    # Afgesproken aandeel in de gezamenlijke kosten (enkel bij verdeling "fixed").
    split_percent: Mapped[Money | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class HouseholdMemberIban(Base):
    """Rekeningnummer van een gezinslid buiten FinanceOS, enkel als HMAC + gemaskeerd."""

    __tablename__ = "household_member_ibans"

    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(
        ForeignKey("household_members.id", ondelete="CASCADE"), index=True
    )
    iban_hmac: Mapped[str] = mapped_column(String(64), unique=True)
    iban_masked: Mapped[str] = mapped_column(String(34))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class HouseholdSettings(Base):
    """Eén rij (id = 1): hoe de gezamenlijke kosten verdeeld worden."""

    __tablename__ = "household_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="single_row"),
        CheckConstraint("split_mode IN ('equal', 'fixed', 'income')", name="split_mode_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    split_mode: Mapped[str] = mapped_column(String(10), server_default="equal")
