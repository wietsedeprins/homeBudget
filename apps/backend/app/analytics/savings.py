"""Voortgang van spaardoelen."""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, ROUND_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SavingsGoal
from app.services.accounts import last_known_balance


@dataclass(frozen=True)
class SavingsProgress:
    goal: SavingsGoal
    current_amount: Decimal
    source: str  # account | manual | none
    as_of: date | None  # datum van het saldo bij een gekoppelde rekening
    remaining: Decimal
    percent: Decimal
    months_left: int | None
    required_per_month: Decimal | None


def months_between(start: date, end: date) -> int:
    """Aantal volle maandovergangen van ``start`` tot ``end`` (min. 0)."""
    return max(0, (end.year - start.year) * 12 + end.month - start.month)


def goal_progress(session: Session, goal: SavingsGoal, today: date) -> SavingsProgress:
    as_of = None
    if goal.account_id is not None:
        balance, as_of = last_known_balance(session, goal.account_id)
        current, source = (balance, "account") if balance is not None else (Decimal("0"), "none")
    elif goal.manual_amount is not None:
        current, source = goal.manual_amount, "manual"
    else:
        current, source = Decimal("0.00"), "none"

    remaining = max(goal.target_amount - current, Decimal("0.00"))
    percent = min(current / goal.target_amount * 100, Decimal(100)).quantize(
        Decimal("0.1"), rounding=ROUND_HALF_UP
    )
    months_left = required = None
    if goal.target_date is not None:
        months_left = months_between(today, goal.target_date)
        if remaining > 0:
            required = (remaining / max(months_left, 1)).quantize(
                Decimal("0.01"), rounding=ROUND_UP
            )
        else:
            required = Decimal("0.00")
    return SavingsProgress(
        goal, current, source, as_of, remaining, max(percent, Decimal("0.0")), months_left, required
    )


def all_progress(session: Session, today: date) -> list[SavingsProgress]:
    goals = session.scalars(select(SavingsGoal).order_by(SavingsGoal.id))
    return [goal_progress(session, g, today) for g in goals]
