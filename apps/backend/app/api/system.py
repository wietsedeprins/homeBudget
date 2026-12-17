"""Meldingen, bewaarde rapporten en systeemstatus (enkel lokale gegevens).

Herstellen van een back-up kan bewust niet via de API, enkel via de CLI
(``python -m app.cli restore``) met bevestiging.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.summaries import parse_month
from app.core.config import get_settings
from app.db.session import get_session
from app.models import Import, JobRun, Report
from app.schemas.finance import MonthStr
from app.schemas.system import (
    BackupFileOut,
    BackupStatusOut,
    JobRunOut,
    NotificationOut,
    NotificationsOut,
    ReportOut,
    ReportSummaryOut,
    SystemStatusOut,
    UnreadOut,
    UpdatedOut,
)
from app.services import backup
from app.services.import_scan import scan_imports
from app.services.jobs import JOB_LABELS, last_run, recent_runs, run_job
from app.services.notifications import list_notifications, mark_read, unread_count
from app.services.reports import generate_monthly_report, report_markdown

SessionDep = Annotated[Session, Depends(get_session)]

notifications_router = APIRouter(prefix="/notifications", tags=["notifications"])
reports_router = APIRouter(prefix="/reports", tags=["reports"])
system_router = APIRouter(prefix="/system", tags=["system"])


# --- Meldingen ------------------------------------------------------------------------------
@notifications_router.get("", response_model=NotificationsOut)
def get_notifications(
    session: SessionDep,
    unread_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> NotificationsOut:
    items = list_notifications(session, unread_only, limit)
    return NotificationsOut(
        unread=unread_count(session),
        items=[NotificationOut.model_validate(n) for n in items],
    )


@notifications_router.get("/unread-count", response_model=UnreadOut)
def get_unread_count(session: SessionDep) -> UnreadOut:
    return UnreadOut(unread=unread_count(session))


@notifications_router.post("/read-all", response_model=UpdatedOut)
def read_all(session: SessionDep) -> UpdatedOut:
    updated = mark_read(session)
    session.commit()
    return UpdatedOut(updated=updated)


@notifications_router.post("/{notification_id}/read", response_model=UpdatedOut)
def read_one(notification_id: int, session: SessionDep) -> UpdatedOut:
    updated = mark_read(session, notification_id)
    session.commit()
    return UpdatedOut(updated=updated)


# --- Rapporten ------------------------------------------------------------------------------
def _get_report(session: Session, report_id: int) -> Report:
    report = session.get(Report, report_id)
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rapport niet gevonden")
    return report


@reports_router.get("", response_model=list[ReportSummaryOut])
def list_reports(session: SessionDep) -> list[Report]:
    return list(session.scalars(select(Report).order_by(Report.period_start.desc()).limit(120)))


@reports_router.post("/monthly", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
def create_monthly_report(session: SessionDep, month: MonthStr) -> Report:
    report = generate_monthly_report(session, parse_month(month))
    session.commit()
    return report


@reports_router.get("/{report_id}", response_model=ReportOut)
def get_report(report_id: int, session: SessionDep) -> Report:
    return _get_report(session, report_id)


@reports_router.get("/{report_id}/markdown")
def get_report_markdown(report_id: int, session: SessionDep) -> Response:
    report = _get_report(session, report_id)
    filename = f"financeos-rapport-{report.period_start.strftime('%Y-%m')}.md"
    return Response(
        report_markdown(report),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# --- Systeem --------------------------------------------------------------------------------
def _job(run: JobRun | None) -> JobRunOut | None:
    if run is None:
        return None
    out = JobRunOut.model_validate(run)
    out.label = JOB_LABELS.get(run.job, run.job)
    return out


@system_router.get("/status", response_model=SystemStatusOut)
def system_status(session: SessionDep) -> SystemStatusOut:
    settings = get_settings()
    last_import = session.scalar(
        select(func.max(Import.created_at)).where(Import.status == "completed")
    )
    return SystemStatusOut(
        scheduler_enabled=settings.financeos_scheduler,
        auto_import=settings.financeos_auto_import,
        import_dir=settings.financeos_import_dir,
        import_scan_minutes=settings.financeos_import_scan_minutes,
        timezone=settings.financeos_timezone,
        last_import_at=last_import,
        last_import_scan=_job(last_run(session, "import_scan")),
        backups=BackupStatusOut(
            configured=bool(settings.financeos_backup_passphrase.get_secret_value()),
            directory=settings.financeos_backup_dir,
            interval_hours=settings.financeos_backup_interval_hours,
            keep=settings.financeos_backup_keep,
            restore_test_days=settings.financeos_restore_test_days,
            files=[BackupFileOut(**vars(f)) for f in backup.list_backups(settings)],
            last_backup=_job(last_run(session, "backup")),
            last_restore_test=_job(last_run(session, "restore_test")),
        ),
        # De importscan (elke paar minuten) staat apart; hier de overige taken.
        recent_jobs=[
            j for r in recent_runs(session, exclude=("import_scan",)) if (j := _job(r)) is not None
        ],
    )


@system_router.post("/import-scan", response_model=JobRunOut)
def run_import_scan(session: SessionDep) -> JobRunOut | None:
    return _job(run_job(session, "import_scan", lambda s: scan_imports(s).message()))


@system_router.post("/backup", response_model=JobRunOut)
def run_backup(session: SessionDep) -> JobRunOut | None:
    return _job(run_job(session, "backup", lambda s: f"{backup.create_backup().name} gemaakt"))


@system_router.post("/restore-test", response_model=JobRunOut)
def run_restore_test(session: SessionDep) -> JobRunOut | None:
    return _job(run_job(session, "restore_test", lambda s: backup.restore_test()))
