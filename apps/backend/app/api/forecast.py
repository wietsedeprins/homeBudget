"""Cashflowvoorspelling: enkel lezen, berekend in de backend."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.analytics.forecast import HORIZONS, cashflow_forecast
from app.api.scope import ScopeDep
from app.db.session import get_session
from app.schemas.forecast import ForecastReportOut

router = APIRouter(prefix="/forecast", tags=["forecast"])
SessionDep = Annotated[Session, Depends(get_session)]


@router.get("/cashflow", response_model=ForecastReportOut)
def get_cashflow(
    session: SessionDep,
    scope: ScopeDep,
    days: Annotated[int, Query(description="Horizon in dagen: 30, 60 of 90")] = 90,
) -> ForecastReportOut:
    if days not in HORIZONS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Kies 30, 60 of 90 dagen.")
    return ForecastReportOut.model_validate(cashflow_forecast(session, scope, days))
