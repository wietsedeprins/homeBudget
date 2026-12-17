"""Schema's voor meldingen, bewaarde rapporten en systeemstatus (Sprint 5)."""

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    severity: Literal["info", "warning", "error"]
    title: str
    body: str
    link: str | None
    created_at: datetime
    read_at: datetime | None


class NotificationsOut(BaseModel):
    unread: int
    items: list[NotificationOut]


class UnreadOut(BaseModel):
    unread: int


class UpdatedOut(BaseModel):
    updated: int


class ReportSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    period_start: date
    period_end: date
    title: str
    created_at: datetime


class ReportOut(ReportSummaryOut):
    content: dict[str, Any]


class JobRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job: str
    label: str = ""
    status: Literal["running", "ok", "failed"]
    message: str
    started_at: datetime
    finished_at: datetime | None


class BackupFileOut(BaseModel):
    name: str
    size: int
    created_at: datetime


class BackupStatusOut(BaseModel):
    configured: bool
    directory: str
    interval_hours: int
    keep: int
    restore_test_days: int
    files: list[BackupFileOut]
    last_backup: JobRunOut | None
    last_restore_test: JobRunOut | None


class SystemStatusOut(BaseModel):
    scheduler_enabled: bool
    auto_import: bool
    import_dir: str
    import_scan_minutes: int
    timezone: str
    last_import_at: datetime | None
    last_import_scan: JobRunOut | None
    backups: BackupStatusOut
    recent_jobs: list[JobRunOut]
