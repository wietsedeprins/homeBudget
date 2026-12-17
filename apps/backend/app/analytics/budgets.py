"""Budgetbenutting per maand."""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.analytics.scope import ALL_VISIBLE, AccountScope
from app.analytics.summaries import add_months, first_of_month
from app.models import Budget, Category, Transaction

WARNING_THRESHOLD = Decimal("80")


@dataclass(frozen=True)
class BudgetStatus:
    budget_id: int
    category_id: int
    category_name: str
    month: date
    currency: str
    amount: Decimal
    spent: Decimal  # netto uitgaven in de categorie (terugbetalingen verlagen dit)
    remaining: Decimal
    percent_used: Decimal  # 1 decimaal
    status: str  # ok | warning | over


def active_budgets(session: Session, month: date) -> list[Budget]:
    """Per categorie het budget met de meest recente startmaand die ``month`` dekt."""
    month = first_of_month(month)
    candidates = session.scalars(
        select(Budget)
        .where(
            Budget.start_month <= month,
            or_(Budget.end_month.is_(None), Budget.end_month >= month),
        )
        .order_by(Budget.category_id, Budget.start_month.desc())
    )
    chosen: dict[int, Budget] = {}
    for budget in candidates:
        chosen.setdefault(budget.category_id, budget)
    return list(chosen.values())


def budget_status(
    session: Session, month: date, scope: AccountScope = ALL_VISIBLE
) -> list[BudgetStatus]:
    month = first_of_month(month)
    result = []
    for budget in active_budgets(session, month):
        net = session.scalar(
            select(func.coalesce(func.sum(Transaction.amount), Decimal("0.00"))).where(
                Transaction.category_id == budget.category_id,
                Transaction.currency == budget.currency,
                Transaction.booking_date >= month,
                Transaction.booking_date < add_months(month, 1),
                scope.clause(),
            )
        )
        spent = -net
        percent = (spent / budget.amount * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        if spent > budget.amount:
            status = "over"
        elif percent >= WARNING_THRESHOLD:
            status = "warning"
        else:
            status = "ok"
        name = session.scalar(select(Category.name).where(Category.id == budget.category_id))
        result.append(
            BudgetStatus(
                budget_id=budget.id,
                category_id=budget.category_id,
                category_name=name or "",
                month=month,
                currency=budget.currency,
                amount=budget.amount,
                spent=spent,
                remaining=budget.amount - spent,
                percent_used=percent,
                status=status,
            )
        )
    return sorted(result, key=lambda s: s.percent_used, reverse=True)
