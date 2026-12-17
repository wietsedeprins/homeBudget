"""Besparingskansen: berekend in de backend, enkel lokaal te verbergen of terug te tonen."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.analytics.opportunities import savings_opportunities
from app.api.scope import ScopeDep
from app.db.session import get_session
from app.models import InsightDismissal
from app.schemas.opportunities import DismissIn, OpportunityReportOut
from app.schemas.system import UpdatedOut

router = APIRouter(prefix="/savings", tags=["savings"])
SessionDep = Annotated[Session, Depends(get_session)]


@router.get("/opportunities", response_model=OpportunityReportOut)
def get_opportunities(session: SessionDep, scope: ScopeDep) -> OpportunityReportOut:
    return OpportunityReportOut.model_validate(savings_opportunities(session, scope))


@router.post("/opportunities/dismiss", response_model=UpdatedOut)
def dismiss(body: DismissIn, session: SessionDep) -> UpdatedOut:
    inserted = session.scalars(
        insert(InsightDismissal)
        .values(key=body.key)
        .on_conflict_do_nothing()
        .returning(InsightDismissal.id)
    ).all()
    session.commit()
    return UpdatedOut(updated=len(inserted))


@router.post("/opportunities/restore", response_model=UpdatedOut)
def restore(body: DismissIn, session: SessionDep) -> UpdatedOut:
    removed = session.scalars(
        delete(InsightDismissal)
        .where(InsightDismissal.key == body.key)
        .returning(InsightDismissal.id)
    ).all()
    session.commit()
    return UpdatedOut(updated=len(removed))
