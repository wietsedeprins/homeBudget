"""Meldingen in de webinterface (lokaal; er wordt niets naar buiten verstuurd).

Meldingsteksten bevatten nooit rekeningnummers, mededelingen of individuele verrichtingen;
enkel aggregaten (bv. een budget of het aantal nieuwe verrichtingen).
"""

from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Notification

SEVERITIES = ("info", "warning", "error")


def notify(
    session: Session,
    kind: str,
    severity: str,
    title: str,
    body: str = "",
    link: str | None = None,
    dedup_key: str | None = None,
) -> bool:
    """Melding toevoegen; met ``dedup_key`` hoogstens één keer. Geeft True als ze nieuw is.

    Commit niet: de aanroeper beslist (meestal samen met het werk dat de melding veroorzaakt).
    """
    if severity not in SEVERITIES:
        raise ValueError(f"onbekende ernst: {severity}")
    stmt = (
        insert(Notification)
        .values(
            kind=kind,
            severity=severity,
            title=title[:200],
            body=body,
            link=link,
            dedup_key=dedup_key,
        )
        .on_conflict_do_nothing(index_elements=["household_id", "dedup_key"])
        .returning(Notification.id)
    )
    return session.execute(stmt).scalar() is not None


def unread_count(session: Session) -> int:
    return (
        session.scalar(
            select(func.count()).select_from(Notification).where(Notification.read_at.is_(None))
        )
        or 0
    )


def list_notifications(
    session: Session, unread_only: bool = False, limit: int = 50
) -> list[Notification]:
    stmt = select(Notification).order_by(Notification.created_at.desc(), Notification.id.desc())
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    return list(session.scalars(stmt.limit(limit)))


def mark_read(session: Session, notification_id: int | None = None) -> int:
    """Eén melding (of alle, zonder id) als gelezen markeren. Geeft het aantal terug."""
    stmt = update(Notification).where(Notification.read_at.is_(None))
    if notification_id is not None:
        stmt = stmt.where(Notification.id == notification_id)
    result = session.execute(stmt.values(read_at=datetime.now(UTC)))
    return result.rowcount or 0
