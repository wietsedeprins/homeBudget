"""Read-only endpoints voor rekeningen en transacties."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.models import Transaction
from app.schemas.banking import AccountOut, TransactionOut, TransactionPage
from app.services.accounts import list_accounts

router = APIRouter(tags=["banking"])
SessionDep = Annotated[Session, Depends(get_session)]


@router.get("/accounts", response_model=list[AccountOut])
def get_accounts(session: SessionDep) -> list[AccountOut]:
    return list_accounts(session)


@router.get("/transactions", response_model=TransactionPage)
def get_transactions(
    session: SessionDep,
    account_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    category_id: int | None = None,
    uncategorized: bool = False,
    recurring: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TransactionPage:
    filters = []
    if account_id is not None:
        filters.append(Transaction.account_id == account_id)
    if date_from is not None:
        filters.append(Transaction.booking_date >= date_from)
    if date_to is not None:
        filters.append(Transaction.booking_date <= date_to)
    if category_id is not None:
        filters.append(Transaction.category_id == category_id)
    if uncategorized:
        filters.append(Transaction.category_id.is_(None))
    if recurring is not None:
        filters.append(Transaction.is_recurring.is_(recurring))
    if q:
        pattern = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        filters.append(
            or_(
                Transaction.description.ilike(pattern, escape="\\"),
                Transaction.counterparty.ilike(pattern, escape="\\"),
                Transaction.free_message.ilike(pattern, escape="\\"),
            )
        )

    total = session.scalar(select(func.count()).select_from(Transaction).where(*filters)) or 0
    items = session.scalars(
        select(Transaction)
        .where(*filters)
        .order_by(Transaction.booking_date.desc(), Transaction.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return TransactionPage(
        items=[TransactionOut.model_validate(t) for t in items],
        total=total,
        limit=limit,
        offset=offset,
    )
