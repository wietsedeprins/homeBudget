"""Automatisering (Sprint 5): meldingen, bewaarde maandrapporten en uitgevoerde taken."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import Date, DateTime, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin


class Notification(TenantMixin, Base):
    """Melding in de webinterface. Bevat nooit rekeningnummers of individuele verrichtingen.

    ``dedup_key`` voorkomt dat dezelfde melding (bv. "budget Boodschappen december
    overschreden") bij elke controle opnieuw verschijnt.
    """

    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("household_id", "dedup_key", name="uq_notifications_household_dedup_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))
    severity: Mapped[str] = mapped_column(String(10))  # info | warning | error
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, server_default="")
    link: Mapped[str | None] = mapped_column(String(200))
    dedup_key: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Report(TenantMixin, Base):
    """Bewaard maandrapport: de cijfers zoals FinanceOS ze op dat moment berekende."""

    __tablename__ = "reports"
    __table_args__ = (
        UniqueConstraint(
            "household_id", "kind", "period_start", name="uq_reports_household_kind_period_start"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))  # monthly
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class JobRun(TenantMixin, Base):
    """Logboek van geplande taken (importscan, back-up, hersteltest, ...)."""

    __tablename__ = "job_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    job: Mapped[str] = mapped_column(String(40), index=True)
    status: Mapped[str] = mapped_column(String(10))  # running | ok | failed
    message: Mapped[str] = mapped_column(String(500), server_default="")
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InsightDismissal(TenantMixin, Base):
    """Door de gebruiker verborgen besparingskans (op sleutel; een gewijzigde kans krijgt een
    nieuwe sleutel en verschijnt dus opnieuw)."""

    __tablename__ = "insight_dismissals"
    __table_args__ = (
        UniqueConstraint("household_id", "key", name="uq_insight_dismissals_household_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(200))
    dismissed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
