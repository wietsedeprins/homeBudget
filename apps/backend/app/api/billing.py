"""Abonnement van het gezin (Sprint 12). Iedereen ziet de status; enkel beheerders betalen of
zeggen op. De Mollie-webhook staat in een aparte router zonder aanmelding."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Form, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import AdminUser, CurrentUser
from app.db.session import get_session
from app.db.tenant import all_accounts
from app.models import Account, Plan, User
from app.services.billing import (
    BillingError,
    billing_state,
    cancel,
    handle_webhook,
    public_plans,
    start_checkout,
)
from app.services.mollie import MollieError

router = APIRouter(prefix="/billing", tags=["billing"])
webhooks = APIRouter(prefix="/billing/webhook", tags=["billing"])
SessionDep = Annotated[Session, Depends(get_session)]


class PlanOut(BaseModel):
    code: str
    name: str
    price_month: Decimal
    currency: str
    max_users: int
    max_accounts: int | None


class BillingOut(BaseModel):
    enabled: bool
    status: str
    read_only: bool
    plan: PlanOut | None
    trial_ends_at: datetime | None
    current_period_end: datetime | None
    access_until: datetime | None
    users: int
    accounts: int
    plans: list[PlanOut]


class CheckoutIn(BaseModel):
    plan: Literal["basis", "plus"]


class CheckoutOut(BaseModel):
    checkout_url: str | None


def _plan(plan: Plan) -> PlanOut:
    return PlanOut(
        code=plan.code,
        name=plan.name,
        price_month=plan.price_month,
        currency=plan.currency,
        max_users=plan.max_users,
        max_accounts=plan.max_accounts,
    )


@router.get("", response_model=BillingOut)
def get_billing(session: SessionDep, user: CurrentUser) -> BillingOut:
    state = billing_state(session, user.household_id)
    users = session.scalar(
        select(func.count()).select_from(User).where(User.household_id == user.household_id)
    )
    with all_accounts(session):  # ook privé-rekeningen tellen mee voor de limiet
        accounts = session.scalar(select(func.count()).select_from(Account))
    return BillingOut(
        enabled=state.enabled,
        status=state.status,
        read_only=state.read_only,
        plan=_plan(state.plan) if state.plan else None,
        trial_ends_at=state.trial_ends_at,
        current_period_end=state.current_period_end,
        access_until=state.access_until,
        users=users or 0,
        accounts=accounts or 0,
        plans=[_plan(p) for p in public_plans(session)] if state.enabled else [],
    )


@router.post("/checkout", response_model=CheckoutOut)
def checkout(body: CheckoutIn, session: SessionDep, admin: AdminUser) -> CheckoutOut:
    """Afrekenen bij Mollie; de frontend stuurt de browser naar ``checkout_url``."""
    try:
        url = start_checkout(session, admin.household_id, admin, body.plan)
    except BillingError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    session.commit()
    return CheckoutOut(checkout_url=url or None)


@router.post("/cancel", status_code=status.HTTP_204_NO_CONTENT)
def cancel_subscription(session: SessionDep, admin: AdminUser) -> Response:
    try:
        cancel(session, admin.household_id)
    except BillingError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@webhooks.post("/mollie", include_in_schema=False)
def mollie_webhook(
    session: SessionDep, payment_id: Annotated[str, Form(alias="id", max_length=40)]
) -> Response:
    """Mollie meldt enkel een id; de status wordt bij Mollie zelf opgevraagd. Altijd 200 voor
    onbekende id's (geen informatie prijsgeven); 503 als Mollie niet bereikbaar is (Mollie
    probeert dan later opnieuw)."""
    try:
        handle_webhook(session, payment_id)
    except MollieError:
        session.rollback()
        return Response(status_code=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response(status_code=status.HTTP_200_OK)
