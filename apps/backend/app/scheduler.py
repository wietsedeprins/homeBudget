"""Geplande taken (APScheduler) in het API-proces.

Een Mac staat niet altijd aan; daarom werken de taken met inhaalcontroles in plaats van vaste
tijdstippen: elk uur kijkt ``maintenance`` wat er nodig is (controles van vandaag gedaan?
back-up ouder dan 24 uur? hersteltest ouder dan 7 dagen? rapport vorige maand klaar?).

Sprint 11: controles en rapporten draaien per gezin; de importmap, back-ups en hersteltests
horen bij het gezin van de beheerder (``FINANCEOS_OPERATOR_HOUSEHOLD``).
"""

import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.safe_logging import describe
from app.db.session import household_ids, household_session
from app.models import JobRun
from app.services import backup
from app.services.checks import daily_checks
from app.services.import_scan import scan_imports
from app.services.jobs import last_run, run_job
from app.services.reports import ensure_previous_month_report

logger = logging.getLogger(__name__)


def _local_now(now: datetime | None = None) -> datetime:
    tz = ZoneInfo(get_settings().financeos_timezone)
    return (now or datetime.now(UTC)).astimezone(tz)


def _ran_ok_today(session: Session, job: str, now: datetime) -> bool:
    run = last_run(session, job, "ok")
    return run is not None and _local_now(run.started_at).date() == _local_now(now).date()


def import_scan_job(session: Session) -> JobRun:
    return run_job(session, "import_scan", lambda s: scan_imports(s).message())


def maintenance(
    session: Session, now: datetime | None = None, operator: bool = True
) -> list[JobRun]:
    """Voer uit wat nodig is voor het gezin van de sessie; geeft de uitgevoerde taken terug.

    ``operator``: ook back-up en hersteltest (enkel voor het gezin van de beheerder).
    """
    settings = get_settings()
    now = now or datetime.now(UTC)
    runs: list[JobRun] = []
    if not _ran_ok_today(session, "daily_checks", now):
        runs.append(run_job(session, "daily_checks", lambda s: daily_checks(s, now, operator)))
    if not _ran_ok_today(session, "monthly_report", now):
        today = _local_now(now).date()
        runs.append(
            run_job(session, "monthly_report", lambda s: ensure_previous_month_report(s, today))
        )
    if operator and settings.financeos_backup_passphrase.get_secret_value():
        last_backup = last_run(session, "backup", "ok")
        if backup.backup_due(
            last_backup.started_at if last_backup else None,
            now,
            settings.financeos_backup_interval_hours,
        ):
            runs.append(
                run_job(session, "backup", lambda s: f"{backup.create_backup().name} gemaakt")
            )
        last_test = last_run(session, "restore_test", "ok")
        if backup.list_backups() and (
            last_test is None
            or now - last_test.started_at >= timedelta(days=settings.financeos_restore_test_days)
        ):
            runs.append(run_job(session, "restore_test", lambda s: backup.restore_test()))
    return runs


def _operator_import_scan() -> None:
    try:
        with household_session(get_settings().financeos_operator_household) as session:
            import_scan_job(session)
    except Exception as exc:  # noqa: BLE001 – de scheduler mag nooit stoppen
        logger.warning("Geplande taak import_scan faalde: %s", describe(exc))


def maintenance_all() -> None:
    """Onderhoud voor elk gezin, elk in een eigen sessie (een fout stopt de rest niet)."""
    operator = get_settings().financeos_operator_household
    for household_id in household_ids():
        try:
            with household_session(household_id) as session:
                maintenance(session, operator=household_id == operator)
        except Exception as exc:  # noqa: BLE001 – de scheduler mag nooit stoppen
            logger.warning("Onderhoud voor gezin %s faalde: %s", household_id, describe(exc))


def create_scheduler() -> BackgroundScheduler:
    settings = get_settings()
    scheduler = BackgroundScheduler(timezone=ZoneInfo(settings.financeos_timezone))
    start = datetime.now(UTC)
    common = {"max_instances": 1, "coalesce": True, "misfire_grace_time": 3600}
    if settings.financeos_auto_import:
        scheduler.add_job(
            _operator_import_scan,
            "interval",
            minutes=max(1, settings.financeos_import_scan_minutes),
            next_run_time=start + timedelta(seconds=20),
            id="import_scan",
            **common,
        )
    scheduler.add_job(
        maintenance_all,
        "interval",
        hours=1,
        next_run_time=start + timedelta(seconds=60),
        id="maintenance",
        **common,
    )
    return scheduler
