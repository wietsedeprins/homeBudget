"""Maandelijkse inkomsten, uitgaven en uitsplitsing per categorie (alles in SQL, exact).

Telregels:
- Categorieën van soort ``transfer`` (interne overschrijving, sparen) tellen niet mee.
- Categorie ``income``: netto som telt als inkomen. Categorie ``expense``: netto som telt als
  uitgave (een terugbetaling in een uitgavencategorie verlaagt dus de uitgaven).
- Zonder categorie: positief = inkomen, negatief = uitgave.
- Uitgaven worden als positief getal gerapporteerd; netto = inkomsten - uitgaven.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import Select, and_, case, func, select
from sqlalchemy.orm import Session

from app.analytics.scope import ALL_VISIBLE, AccountScope
from app.models import Category, Transaction

ZERO = Decimal("0.00")


def first_of_month(d: date) -> date:
    return d.replace(day=1)


def add_months(month: date, n: int) -> date:
    index = month.year * 12 + month.month - 1 + n
    return date(index // 12, index % 12 + 1, 1)


def parse_month(value: str) -> date:
    """'2026-12' -> date(2026, 12, 1)."""
    year, month = value.split("-")
    return date(int(year), int(month), 1)


def latest_month(session: Session) -> date | None:
    latest = session.scalar(select(func.max(Transaction.booking_date)))
    return first_of_month(latest) if latest else None


@dataclass(frozen=True)
class CategoryTotal:
    category_id: int | None
    name: str
    kind: str
    total: Decimal  # netto som, teken zoals in de bank (uitgaven negatief)
    count: int


@dataclass(frozen=True)
class MonthlySummary:
    month: date
    currency: str
    income: Decimal
    expenses: Decimal  # positief
    net: Decimal
    transfers: Decimal  # netto som van transfer-categorieën (ter info)
    transaction_count: int
    uncategorized_count: int
    categories: list[CategoryTotal]


def _base(month: date, currency: str, scope: AccountScope) -> list:
    return [
        Transaction.booking_date >= month,
        Transaction.booking_date < add_months(month, 1),
        Transaction.currency == currency,
        scope.clause(),
    ]


def _kind_expr():
    """Effectieve soort per verrichting: categorie-soort of afgeleid van het teken."""
    return case(
        (Category.kind.is_not(None), Category.kind),
        (Transaction.amount >= 0, "income"),
        else_="expense",
    )


def _joined(stmt: Select) -> Select:
    return stmt.select_from(Transaction).outerjoin(Category, Transaction.category_id == Category.id)


def monthly_summary(
    session: Session, month: date, currency: str = "EUR", scope: AccountScope = ALL_VISIBLE
) -> MonthlySummary:
    month = first_of_month(month)
    filters = _base(month, currency, scope)
    kind = _kind_expr()

    totals = session.execute(
        _joined(
            select(
                func.coalesce(func.sum(case((kind == "income", Transaction.amount))), ZERO),
                func.coalesce(func.sum(case((kind == "expense", Transaction.amount))), ZERO),
                func.coalesce(func.sum(case((kind == "transfer", Transaction.amount))), ZERO),
                func.count(),
                func.count().filter(Transaction.category_id.is_(None)),
            )
        ).where(*filters)
    ).one()
    income, expense_sum, transfers, count, uncategorized = totals

    rows = session.execute(
        _joined(
            select(
                Transaction.category_id,
                func.coalesce(Category.name, "Zonder categorie"),
                kind,
                func.sum(Transaction.amount),
                func.count(),
            )
        )
        .where(*filters)
        .group_by(Transaction.category_id, Category.name, kind)
        .order_by(func.sum(Transaction.amount))
    ).all()

    return MonthlySummary(
        month=month,
        currency=currency,
        income=income,
        expenses=-expense_sum,
        net=income + expense_sum,
        transfers=transfers,
        transaction_count=count,
        uncategorized_count=uncategorized,
        categories=[CategoryTotal(cid, name, k, total, n) for cid, name, k, total, n in rows],
    )


@dataclass(frozen=True)
class MonthTotals:
    month: date
    income: Decimal
    expenses: Decimal
    net: Decimal


def monthly_series(
    session: Session,
    end_month: date,
    months: int = 12,
    currency: str = "EUR",
    scope: AccountScope = ALL_VISIBLE,
) -> list[MonthTotals]:
    """Inkomsten/uitgaven per maand voor ``months`` maanden t.e.m. ``end_month`` (ook lege)."""
    start = add_months(first_of_month(end_month), -(months - 1))
    end = add_months(first_of_month(end_month), 1)
    kind = _kind_expr()
    month_col = func.date_trunc("month", Transaction.booking_date)
    rows = session.execute(
        _joined(
            select(
                month_col,
                func.coalesce(func.sum(case((kind == "income", Transaction.amount))), ZERO),
                func.coalesce(func.sum(case((kind == "expense", Transaction.amount))), ZERO),
            )
        )
        .where(
            and_(
                Transaction.booking_date >= start,
                Transaction.booking_date < end,
                Transaction.currency == currency,
                scope.clause(),
            )
        )
        .group_by(month_col)
    ).all()
    by_month = {m.date(): (inc, exp) for m, inc, exp in rows}
    series = []
    for i in range(months):
        m = add_months(start, i)
        income, expense_sum = by_month.get(m, (ZERO, ZERO))
        series.append(MonthTotals(m, income, -expense_sum, income + expense_sum))
    return series
