"""Finance Engine: categorieën, regels, terugkerende betalingen, budgetten en spaardoelen."""

from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Money, TenantMixin


class Category(TenantMixin, Base):
    """Categorie. ``kind='transfer'`` telt niet mee als inkomen of uitgave (bv. sparen)."""

    __tablename__ = "categories"
    __table_args__ = (
        CheckConstraint("kind IN ('income', 'expense', 'transfer')", name="kind_valid"),
        UniqueConstraint("household_id", "name", name="uq_categories_household_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(10))
    color: Mapped[str | None] = mapped_column(String(7))
    is_system: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CategorizationRule(TenantMixin, Base):
    """Regel: als ``field`` ``pattern`` bevat/is/begint met/als woord bevat, dan ``category_id``.

    Voor ``field='counterparty_iban'`` is ``pattern`` de HMAC van het IBAN en ``label`` de
    gemaskeerde vorm. Hogere ``priority`` wint; bij gelijke prioriteit de oudste regel.
    """

    __tablename__ = "categorization_rules"
    __table_args__ = (
        CheckConstraint(
            "field IN ('description', 'counterparty', 'counterparty_iban', 'free_message')",
            name="field_valid",
        ),
        CheckConstraint(
            "match_type IN ('contains', 'equals', 'starts_with', 'word')", name="match_valid"
        ),
        CheckConstraint("amount_sign IN ('any', 'credit', 'debit')", name="sign_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="CASCADE"))
    field: Mapped[str] = mapped_column(String(20))
    match_type: Mapped[str] = mapped_column(String(15), server_default="contains")
    pattern: Mapped[str] = mapped_column(String(200))
    label: Mapped[str | None] = mapped_column(String(200))
    amount_sign: Mapped[str] = mapped_column(String(10), server_default="any")
    priority: Mapped[int] = mapped_column(server_default=text("100"))
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))
    is_system: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RecurringTransaction(TenantMixin, Base):
    """Herkende terugkerende betaling (abonnement, vaste kost) of terugkerend inkomen."""

    __tablename__ = "recurring_transactions"
    __table_args__ = (
        UniqueConstraint("account_id", "merchant_key", name="uq_recurring_account_merchant"),
        CheckConstraint(
            "frequency IN ('weekly', 'monthly', 'quarterly', 'yearly')", name="frequency_valid"
        ),
        CheckConstraint("status IN ('detected', 'confirmed', 'ignored')", name="status_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    merchant_key: Mapped[str] = mapped_column(String(200))
    name: Mapped[str] = mapped_column(String(200))
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL")
    )
    frequency: Mapped[str] = mapped_column(String(10))
    average_amount: Mapped[Money]
    last_amount: Mapped[Money]
    previous_amount: Mapped[Money | None]
    currency: Mapped[str] = mapped_column(String(3))
    occurrences: Mapped[int]
    first_date: Mapped[date] = mapped_column(Date)
    last_date: Mapped[date] = mapped_column(Date)
    next_expected_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), server_default="detected")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    @property
    def price_changed(self) -> bool:
        return self.previous_amount is not None and self.previous_amount != self.last_amount


class Budget(TenantMixin, Base):
    """Maandbudget voor een uitgavencategorie, geldig vanaf ``start_month`` (eerste dag)."""

    __tablename__ = "budgets"
    __table_args__ = (
        UniqueConstraint("category_id", "start_month", name="uq_budgets_category_start"),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("EXTRACT(DAY FROM start_month) = 1", name="start_first_of_month"),
        CheckConstraint("end_month IS NULL OR end_month >= start_month", name="end_after_start"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="CASCADE"))
    amount: Mapped[Money]
    currency: Mapped[str] = mapped_column(String(3), server_default="EUR")
    start_month: Mapped[date] = mapped_column(Date)
    end_month: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SavingsGoal(TenantMixin, Base):
    """Spaardoel. Voortgang = laatst bekend saldo van ``account_id``, anders ``manual_amount``."""

    __tablename__ = "savings_goals"
    __table_args__ = (CheckConstraint("target_amount > 0", name="target_positive"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    target_amount: Mapped[Money]
    currency: Mapped[str] = mapped_column(String(3), server_default="EUR")
    target_date: Mapped[date | None] = mapped_column(Date)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="SET NULL"))
    manual_amount: Mapped[Money | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
