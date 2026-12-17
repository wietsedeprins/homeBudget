"""Vooraf berekende inzichten per maand. Alle cijfers komen uit SQL/Python; een taalmodel
mag ze enkel verwoorden, nooit zelf herberekenen."""

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.budgets import budget_status
from app.analytics.scope import ALL_VISIBLE, AccountScope
from app.analytics.summaries import (
    ZERO,
    CategoryTotal,
    add_months,
    monthly_series,
    monthly_summary,
)
from app.core.formatting import money, month_name
from app.models import RecurringTransaction

# Drempels voor een opvallende wijziging per categorie t.o.v. de vorige maand.
MIN_CHANGE_AMOUNT = Decimal("25.00")
MIN_CHANGE_RATIO = Decimal("0.20")
MAX_CATEGORY_INSIGHTS = 3


@dataclass(frozen=True)
class Insight:
    kind: str
    severity: str  # info | warning
    title: str
    detail: str
    figures: dict[str, str] = field(default_factory=dict)


def _expense_by_category(totals: list[CategoryTotal]) -> dict[tuple[int | None, str], Decimal]:
    return {(t.category_id, t.name): -t.total for t in totals if t.kind == "expense"}


def _pct(part: Decimal, whole: Decimal) -> Decimal:
    return (part * 100 / whole).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def category_changes(
    current: list[CategoryTotal], previous: list[CategoryTotal], currency: str
) -> list[Insight]:
    now = _expense_by_category(current)
    before = _expense_by_category(previous)
    changes = []
    for key in now.keys() | before.keys():
        cur, prev = now.get(key, ZERO), before.get(key, ZERO)
        diff = cur - prev
        if abs(diff) < MIN_CHANGE_AMOUNT:
            continue
        if prev > 0 and abs(diff) / prev < MIN_CHANGE_RATIO:
            continue
        changes.append((key[1], cur, prev, diff))
    changes.sort(key=lambda c: abs(c[3]), reverse=True)
    insights = []
    for name, cur, prev, diff in changes[:MAX_CATEGORY_INSIGHTS]:
        up = diff > 0
        figures = {"current": str(cur), "previous": str(prev), "change": str(diff)}
        if prev > 0:
            figures["change_percent"] = str(_pct(diff, prev))
        insights.append(
            Insight(
                kind="category_increase" if up else "category_decrease",
                severity="warning" if up else "info",
                title=f"{name}: {'meer' if up else 'minder'} uitgegeven dan vorige maand",
                detail=f"{money(cur, currency)} tegenover {money(prev, currency)} "
                f"({'+' if up else '-'}{money(abs(diff), currency)}).",
                figures=figures,
            )
        )
    return insights


def monthly_insights(
    session: Session, month: date, currency: str = "EUR", scope: AccountScope = ALL_VISIBLE
) -> list[Insight]:
    current = monthly_summary(session, month, currency, scope)
    if current.transaction_count == 0:
        return []
    previous = monthly_summary(session, add_months(month, -1), currency, scope)
    insights: list[Insight] = []

    if current.net < 0:
        insights.append(
            Insight(
                kind="negative_net",
                severity="warning",
                title=f"Meer uitgaven dan inkomsten in {month_name(month)}",
                detail=f"Netto {money(current.net, currency)} (inkomsten "
                f"{money(current.income, currency)}, "
                f"uitgaven {money(current.expenses, currency)}).",
                figures={"net": str(current.net)},
            )
        )

    history = [
        m
        for m in monthly_series(session, add_months(month, -1), 3, currency, scope)
        if m.income != 0 or m.expenses != 0
    ]
    if history:
        average = (sum((m.expenses for m in history), ZERO) / len(history)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if average > 0 and current.expenses > average * Decimal("1.15"):
            insights.append(
                Insight(
                    kind="expenses_above_average",
                    severity="warning",
                    title="Uitgaven hoger dan gemiddeld",
                    detail=f"{money(current.expenses, currency)} tegenover gemiddeld "
                    f"{money(average, currency)} over de {len(history)} voorgaande maand(en).",
                    figures={
                        "expenses": str(current.expenses),
                        "average": str(average),
                        "months": str(len(history)),
                    },
                )
            )

    insights.extend(category_changes(current.categories, previous.categories, currency))

    for b in budget_status(session, month, scope):
        if b.status == "ok":
            continue
        over = b.status == "over"
        insights.append(
            Insight(
                kind="budget_over" if over else "budget_warning",
                severity="warning",
                title=f"Budget {b.category_name} {'overschreden' if over else 'bijna op'}",
                detail=f"{money(b.spent, b.currency)} van {money(b.amount, b.currency)} "
                f"({str(b.percent_used).replace('.', ',')} %).",
                figures={
                    "spent": str(b.spent),
                    "amount": str(b.amount),
                    "percent": str(b.percent_used),
                },
            )
        )

    next_month = add_months(month, 1)
    changed = session.scalars(
        select(RecurringTransaction).where(
            RecurringTransaction.status != "ignored",
            scope.clause(RecurringTransaction.account_id),
            RecurringTransaction.last_date >= month,
            RecurringTransaction.last_date < next_month,
            RecurringTransaction.previous_amount.is_not(None),
            RecurringTransaction.last_amount != RecurringTransaction.previous_amount,
        )
    ).all()
    for r in changed:
        if not r.price_changed:
            continue
        insights.append(
            Insight(
                kind="price_change",
                severity="info",
                title=f"Bedrag van {r.name} gewijzigd",
                detail=f"Nu {money(r.last_amount, r.currency)}, vorige keer "
                f"{money(r.previous_amount or ZERO, r.currency)}.",
                figures={"last": str(r.last_amount), "previous": str(r.previous_amount)},
            )
        )

    if current.uncategorized_count > 0:
        insights.append(
            Insight(
                kind="uncategorized",
                severity="info",
                title=f"{current.uncategorized_count} verrichting(en) zonder categorie",
                detail="Een categorie toekennen maakt de uitsplitsing per categorie vollediger.",
                figures={"count": str(current.uncategorized_count)},
            )
        )
    return insights
