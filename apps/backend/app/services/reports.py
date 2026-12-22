"""Bewaarde maandrapporten.

Een rapport is een momentopname van de cijfers die FinanceOS berekende (dezelfde inhoud als
de MCP-tool ``generate_monthly_report``). Automatisch aangemaakt voor de vorige maand zodra
die volledig geïmporteerd is: er bestaan dan verrichtingen ná het einde van die maand.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.analytics.summaries import add_months, first_of_month
from app.api.mcp import build_monthly_report
from app.core.formatting import money, month_name
from app.models import Report, Transaction
from app.services.notifications import notify


def generate_monthly_report(session: Session, month: date) -> Report:
    """Maak of vervang het rapport van ``month``. Commit niet."""
    month = first_of_month(month)
    report = build_monthly_report(session, month)
    content = report.model_dump(mode="json")
    values = {
        "kind": "monthly",
        "period_start": month,
        "period_end": add_months(month, 1) - timedelta(days=1),
        "title": report.title,
        "content": content,
    }
    stmt = insert(Report).values(**values)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_reports_household_kind_period_start",
        set_={
            "title": stmt.excluded.title,
            "content": stmt.excluded.content,
            "created_at": func.now(),
        },
    ).returning(Report.id)
    report_id = session.execute(stmt).scalar_one()
    session.flush()
    obj = session.get(Report, report_id)
    assert obj is not None  # noqa: S101 – net ingevoegd
    session.refresh(obj)
    return obj


def ensure_previous_month_report(session: Session, today: date) -> str:
    """Taak: rapport van de vorige maand aanmaken als het er nog niet is en de maand volledig is."""
    current = first_of_month(today)
    previous = add_months(current, -1)
    exists = session.scalar(
        select(Report.id).where(Report.kind == "monthly", Report.period_start == previous)
    )
    if exists:
        return f"Rapport {month_name(previous)} bestaat al"
    has_month = session.scalar(
        select(func.count())
        .select_from(Transaction)
        .where(Transaction.booking_date >= previous, Transaction.booking_date < current)
    )
    complete = session.scalar(
        select(func.count()).select_from(Transaction).where(Transaction.booking_date >= current)
    )
    if not has_month or not complete:
        return f"{month_name(previous)} nog niet volledig geïmporteerd"
    report = generate_monthly_report(session, previous)
    notify(
        session,
        "report_ready",
        "info",
        f"{report.title} is klaar",
        "Het rapport staat bij Rapporten. Vraag Claude om toelichting met de tool "
        "generate_monthly_report.",
        link=f"/rapporten?id={report.id}",
        dedup_key=f"report:{previous.isoformat()}",
    )
    session.commit()
    return f"{report.title} aangemaakt"


def _fmt(amount: str | None, currency: str = "EUR", absolute: bool = False) -> str:
    if amount is None:
        return "–"
    value = Decimal(amount)
    return money(abs(value) if absolute else value, currency)


def _when(iso: str | None) -> str:
    if not iso:
        return "onbekend"
    return datetime.fromisoformat(iso).strftime("%d/%m/%Y %H:%M")


def report_markdown(report: Report) -> str:
    """Leesbare Markdown-versie (enkel aggregaten, geen individuele verrichtingen)."""
    c: dict[str, Any] = report.content
    s = c["summary"]
    cur = s.get("currency", "EUR")
    meta = c["meta"]
    lines = [
        f"# {report.title}",
        "",
        f"Periode {report.period_start.strftime('%d/%m/%Y')} – "
        f"{report.period_end.strftime('%d/%m/%Y')}. Laatst geïmporteerde KBC-gegevens "
        f"(laatste import: {_when(meta.get('last_import_at'))}), geen live saldo.",
        "",
        "## Resultaat",
        "",
        "| | Bedrag |",
        "|---|---:|",
        f"| Inkomsten | {_fmt(s['income'], cur)} |",
        f"| Uitgaven | {_fmt(s['expenses'], cur)} |",
        f"| Netto | {_fmt(s['net'], cur)} |",
    ]
    if s.get("previous_net") is not None:
        lines.append(f"| Netto vorige maand | {_fmt(s['previous_net'], cur)} |")
    if c["top_expense_categories"]:
        lines += ["", "## Grootste uitgaven", "", "| Categorie | Bedrag |", "|---|---:|"]
        lines += [
            f"| {t['category']} | {_fmt(t['total'], cur, absolute=True)} |"
            for t in c["top_expense_categories"]
        ]
    if c["budgets"]:
        lines += [
            "",
            "## Budgetten",
            "",
            "| Categorie | Budget | Besteed | Status |",
            "|---|---:|---:|---|",
        ]
        status = {"ok": "op schema", "warning": "bijna op", "over": "overschreden"}
        lines += [
            f"| {b['category']} | {_fmt(b['amount'], b['currency'])} | "
            f"{_fmt(b['spent'], b['currency'])} | {status.get(b['status'], b['status'])} |"
            for b in c["budgets"]
        ]
    if c["insights"]:
        lines += ["", "## Opvallend", ""]
        lines += [f"- **{i['title']}** {i['detail']}" for i in c["insights"]]
    if c["recurring_changes"]:
        lines += ["", "## Prijswijzigingen vaste betalingen", ""]
        lines += [
            f"- {r['name']}: {_fmt(r['previous_amount'], r['currency'], absolute=True)} → "
            f"{_fmt(r['last_amount'], r['currency'], absolute=True)}"
            for r in c["recurring_changes"]
        ]
    dq = c["data_quality"]
    if dq.get("uncategorized_count"):
        lines += ["", f"_{dq['uncategorized_count']} verrichting(en) zonder categorie._"]
    lines += ["", "_Opgemaakt door FinanceOS; alle bedragen zijn exact berekend._", ""]
    return "\n".join(lines)
