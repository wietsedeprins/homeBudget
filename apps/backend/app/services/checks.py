"""Dagelijkse controles die meldingen opleveren (budgetten, prijswijzigingen, oude gegevens).

Elke melding heeft een ``dedup_key``, zodat ze maar één keer verschijnt.
"""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.budgets import budget_status
from app.analytics.forecast import cashflow_forecast
from app.analytics.opportunities import NOTIFY_MIN_YEARLY, savings_opportunities
from app.analytics.summaries import first_of_month
from app.core.config import get_settings
from app.core.formatting import money, month_name
from app.models import Import, RecurringTransaction
from app.services.jobs import prune_history
from app.services.notifications import notify

PRICE_CHANGE_WINDOW_DAYS = 35


def check_budgets(session: Session, today: date) -> int:
    month = first_of_month(today)
    created = 0
    for b in budget_status(session, month):
        if b.status == "ok":
            continue
        over = b.status == "over"
        title = (
            f"Budget {b.category_name} overschreden"
            if over
            else f"Budget {b.category_name} bijna op ({b.percent_used} %)"
        )
        body = (
            f"{month_name(month).capitalize()}: {money(b.spent, b.currency)} besteed van "
            f"{money(b.amount, b.currency)}."
        )
        created += notify(
            session,
            "budget_over" if over else "budget_warning",
            "warning",
            title,
            body,
            link="/budgetten",
            dedup_key=f"budget:{b.status}:{month.isoformat()}:{b.budget_id}",
        )
    return created


def check_price_changes(session: Session, today: date) -> int:
    since = today - timedelta(days=PRICE_CHANGE_WINDOW_DAYS)
    rows = session.scalars(
        select(RecurringTransaction).where(
            RecurringTransaction.status != "ignored",
            RecurringTransaction.previous_amount.is_not(None),
            RecurringTransaction.previous_amount != RecurringTransaction.last_amount,
            RecurringTransaction.last_date >= since,
        )
    )
    created = 0
    for r in rows:
        previous = r.previous_amount or Decimal("0")
        created += notify(
            session,
            "price_change",
            "warning" if abs(r.last_amount) > abs(previous) else "info",
            f"Prijswijziging: {r.name}",
            f"Van {money(abs(previous), r.currency)} naar {money(abs(r.last_amount), r.currency)} "
            f"(laatste keer op {r.last_date.strftime('%d/%m/%Y')}).",
            link="/abonnementen",
            dedup_key=f"price:{r.id}:{r.last_date.isoformat()}",
        )
    return created


def check_stale_imports(session: Session, now: datetime) -> int:
    days = get_settings().financeos_stale_import_days
    last = session.scalar(select(func.max(Import.created_at)).where(Import.status == "completed"))
    if last is None or now - last < timedelta(days=days):
        return 0
    year, week, _ = now.date().isocalendar()
    age = (now - last).days
    return int(
        notify(
            session,
            "stale_import",
            "info",
            "Tijd voor een nieuwe KBC-export",
            f"De laatste import is {age} dagen oud. Exporteer je verrichtingen in KBC Touch en "
            "zet het bestand in data/imports of gebruik Importeren.",
            link="/import",
            dedup_key=f"stale:{year}-W{week:02d}",
        )
    )


def check_backup_configured(session: Session) -> int:
    if get_settings().financeos_backup_passphrase.get_secret_value():
        return 0
    return int(
        notify(
            session,
            "backup_unconfigured",
            "warning",
            "Back-ups zijn niet ingesteld",
            "Zet FINANCEOS_BACKUP_PASSPHRASE in .env en herstart de backend; FinanceOS maakt "
            "dan dagelijks een versleutelde back-up in data/backups.",
            link="/systeem",
            dedup_key="backup_unconfigured",
        )
    )


WEAK_SECRET_KEYS = {"", "change-me", "changeme", "secret", "test-only-secret-key"}
MIN_SECRET_KEY = 32


def check_secret_key(session: Session) -> int:
    """Waarschuw bij een zwakke FINANCEOS_SECRET_KEY (niet blokkeren: wijzigen na de eerste
    import zou bestaande rekeningen onherkenbaar maken)."""
    key = get_settings().financeos_secret_key.get_secret_value()
    if len(key) >= MIN_SECRET_KEY and key.lower() not in WEAK_SECRET_KEYS:
        return 0
    return int(
        notify(
            session,
            "weak_secret_key",
            "warning",
            "FINANCEOS_SECRET_KEY is zwak",
            "Gebruik een willekeurige sleutel van minstens 32 tekens (openssl rand -hex 32). "
            "Wijzig hem enkel vóór de eerste import of samen met een nieuwe import van alle "
            "rekeningen; zie docs/SECURITY.md.",
            link="/systeem",
            dedup_key="weak_secret_key",
        )
    )


def check_savings_opportunities(session: Session) -> int:
    """Eén melding per nieuwe besparingskans vanaf € 50 per jaar (alle zichtbare rekeningen)."""
    report = savings_opportunities(session)
    created = 0
    for o in report.opportunities:
        if o.dismissed or o.yearly_saving is None or o.yearly_saving < NOTIFY_MIN_YEARLY:
            continue
        created += notify(
            session,
            "savings",
            "info",
            f"Besparingskans: {o.title}"[:200],
            f"Tot {money(o.yearly_saving, o.currency)} per jaar. De berekening staat op de "
            "pagina Besparen.",
            link="/besparen",
            dedup_key=f"savings:{o.key}"[:120],
        )
    return created


CASHFLOW_NOTIFY_DAYS = 30


def check_cashflow(session: Session, today: date) -> int:
    """Waarschuw wanneer een zichtbare rekening de komende 30 dagen onder haar drempel dreigt
    te zakken. Eén melding per rekening en vertrekpunt (nieuwe import = nieuwe beoordeling);
    niet bij verouderde gegevens (daarvoor bestaat de importmelding)."""
    report = cashflow_forecast(session, horizon_days=CASHFLOW_NOTIFY_DAYS, today=today)
    if report.is_stale:
        return 0
    starts = {a.account_id: a for a in report.accounts}
    created = 0
    for w in report.warnings:
        account = starts[w.account_id]
        created += notify(
            session,
            "cashflow",
            "warning",
            f"Saldo {w.account_label} dreigt onder {money(w.threshold, w.currency)} te zakken"[
                :200
            ],
            f"Volgens de voorspelling vanaf {w.date.strftime('%d/%m/%Y')}; laagste verwachte "
            f"saldo {money(w.balance, w.currency)}. Vertrekpunt: laatst geïmporteerd saldo van "
            f"{account.start_date.strftime('%d/%m/%Y')}.",
            link="/cashflow",
            dedup_key=(f"cashflow:{w.account_id}:{account.start_date.isoformat()}:{w.threshold}")[
                :120
            ],
        )
    return created


def _check_billing(session: Session, now: datetime) -> int:
    from app.db.tenant import current_household
    from app.services.billing import check_trial_ending

    household_id = current_household(session)
    return check_trial_ending(session, household_id, now) if household_id is not None else 0


def daily_checks(session: Session, now: datetime | None = None, operator: bool = True) -> str:
    """Controles voor het gezin van de sessie; ``operator``: ook de installatiecontroles
    (back-up, sleutel), enkel voor het gezin van de beheerder."""
    now = now or datetime.now(UTC)
    today = now.date()
    counts = (
        check_budgets(session, today),
        check_price_changes(session, today),
        check_stale_imports(session, now),
        check_backup_configured(session) if operator else 0,
        check_secret_key(session) if operator else 0,
        check_savings_opportunities(session),
        check_cashflow(session, today),
        _check_billing(session, now),
    )
    pruned = prune_history(session, now)
    session.commit()
    message = f"{sum(counts)} nieuwe melding(en)"
    return message + (f", {pruned} oude regel(s) opgeruimd" if pruned else "")
