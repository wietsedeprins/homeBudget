"""Uitvoeren en registreren van geplande taken (logboek in ``job_runs``).

Een taak die faalt, maakt een foutmelding aan (hoogstens één per taak per dag) en logt enkel
het fouttype: foutteksten kunnen gegevens bevatten.
"""

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.safe_logging import describe
from app.models import JobRun, Notification
from app.services.notifications import notify

logger = logging.getLogger(__name__)

JOB_LABELS = {
    "import_scan": "Importdetectie",
    "monthly_report": "Maandrapport",
    "daily_checks": "Dagelijkse controles",
    "backup": "Back-up",
    "restore_test": "Hersteltest",
}


class JobError(Exception):
    """Verwachte fout met een veilige, Nederlandstalige boodschap voor gebruiker en log."""


def run_job(session: Session, job: str, fn: Callable[[Session], str]) -> JobRun:
    """Voer ``fn`` uit, registreer het resultaat en geef de afgewerkte ``JobRun`` terug."""
    run = JobRun(job=job, status="running", message="")
    session.add(run)
    session.commit()
    try:
        message = fn(session)
        run.status, run.message = "ok", (message or "")[:500]
    except Exception as exc:  # noqa: BLE001 – elke fout moet geregistreerd worden
        session.rollback()
        safe = str(exc) if isinstance(exc, JobError) else f"Onverwachte fout ({type(exc).__name__})"
        logger.warning("Taak %s mislukt: %s", job, describe(exc))
        run.status, run.message = "failed", safe[:500]
        label = JOB_LABELS.get(job, job)
        notify(
            session,
            "job_failed",
            "error",
            f"{label} mislukt",
            safe,
            link="/systeem",
            dedup_key=f"job_failed:{job}:{datetime.now(UTC).date().isoformat()}",
        )
    run.finished_at = datetime.now(UTC)
    session.commit()
    return run


def last_run(session: Session, job: str, status: str | None = None) -> JobRun | None:
    stmt = select(JobRun).where(JobRun.job == job)
    if status:
        stmt = stmt.where(JobRun.status == status)
    return session.scalar(stmt.order_by(JobRun.started_at.desc(), JobRun.id.desc()).limit(1))


def recent_runs(session: Session, limit: int = 20, exclude: tuple[str, ...] = ()) -> list[JobRun]:
    stmt = select(JobRun).order_by(JobRun.started_at.desc(), JobRun.id.desc())
    if exclude:
        stmt = stmt.where(JobRun.job.not_in(exclude))
    return list(session.scalars(stmt.limit(limit)))


# Bewaartermijnen: de importscan draait elke paar minuten, de rest hooguit dagelijks.
KEEP_IMPORT_SCANS = timedelta(days=2)
KEEP_JOB_RUNS = timedelta(days=180)
KEEP_READ_NOTIFICATIONS = timedelta(days=180)


def prune_history(session: Session, now: datetime) -> int:
    """Oude logboekregels en gelezen meldingen opruimen. Commit niet."""
    removed = session.execute(
        delete(JobRun).where(
            JobRun.job == "import_scan", JobRun.started_at < now - KEEP_IMPORT_SCANS
        )
    ).rowcount
    removed += session.execute(
        delete(JobRun).where(JobRun.started_at < now - KEEP_JOB_RUNS)
    ).rowcount
    removed += session.execute(
        delete(Notification).where(
            Notification.read_at.is_not(None),
            Notification.read_at < now - KEEP_READ_NOTIFICATIONS,
        )
    ).rowcount
    return removed or 0
