"""Publieke informatie zonder aanmelden (Sprint 12): uitbater, registratie, plannen.

Bevat nooit gegevens van gezinnen.
"""

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.auth import registration_open
from app.core.config import get_settings
from app.db.session import get_session
from app.services.billing import public_plans

router = APIRouter(prefix="/public", tags=["public"])


class PublicPlan(BaseModel):
    code: str
    name: str
    price_month: Decimal
    currency: str
    max_users: int
    max_accounts: int | None


class PublicInfo(BaseModel):
    public: bool
    registration_open: bool
    billing: bool
    trial_days: int
    operator_name: str
    contact_email: str
    plans: list[PublicPlan]


@router.get("/info", response_model=PublicInfo)
def info(session: Annotated[Session, Depends(get_session)]) -> PublicInfo:
    settings = get_settings()
    plans = public_plans(session) if settings.financeos_billing else []
    return PublicInfo(
        public=settings.financeos_public,
        registration_open=registration_open(),
        billing=settings.financeos_billing,
        trial_days=settings.financeos_trial_days,
        operator_name=settings.financeos_operator_name,
        contact_email=settings.financeos_contact_email,
        plans=[
            PublicPlan(
                code=p.code,
                name=p.name,
                price_month=p.price_month,
                currency=p.currency,
                max_users=p.max_users,
                max_accounts=p.max_accounts,
            )
            for p in plans
        ],
    )
