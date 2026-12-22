"""Read-only endpoints voor rekeningen en transacties."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.analytics.scope import ScopeError, resolve_scope
from app.api.deps import CurrentUser
from app.db.session import get_session
from app.models import Account, AuditLog, HouseholdMember, Transaction, User
from app.schemas.banking import AccountOut, AccountUpdate, TransactionOut, TransactionPage
from app.services.accounts import list_accounts

router = APIRouter(tags=["banking"])
SessionDep = Annotated[Session, Depends(get_session)]


@router.get("/accounts", response_model=list[AccountOut])
def get_accounts(session: SessionDep) -> list[AccountOut]:
    return list_accounts(session)


def _check_visibility(account: Account, changes: dict, user: User) -> None:
    """Privé = enkel het gezinslid van de gebruiker; gezamenlijke rekeningen zijn nooit privé."""
    unprocessable = status.HTTP_422_UNPROCESSABLE_CONTENT
    visibility = changes.get("visibility", account.visibility)
    owner = changes.get("owner_member_id", account.owner_member_id)
    kind = changes.get("kind", account.kind)
    is_own = user.member_id is not None and account.owner_member_id == user.member_id
    if "visibility" in changes and changes["visibility"] != account.visibility and not is_own:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Enkel de eigenaar van de rekening (gekoppeld gezinslid) kan dit wijzigen.",
        )
    if visibility == "private":
        if kind == "joint":
            raise HTTPException(unprocessable, "Een gezamenlijke rekening is altijd gedeeld.")
        if owner is None or owner != user.member_id:
            raise HTTPException(
                unprocessable, "Een privé-rekening hoort bij jouw gezinslid; maak ze eerst gedeeld."
            )


@router.patch("/accounts/{account_id}", response_model=AccountOut)
def update_account(
    account_id: int, body: AccountUpdate, session: SessionDep, user: CurrentUser
) -> AccountOut:
    """Naam, soort, zichtbaarheid in analyses en privé/gedeeld. Enkel lokaal; nooit iets bij
    de bank. Een privé-rekening is enkel zichtbaar (en dus wijzigbaar) voor haar eigenaar."""
    account = session.get(Account, account_id)
    if account is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rekening niet gevonden.")
    changes = body.model_dump(exclude_unset=True)
    for key in ("kind", "is_hidden", "visibility"):
        if changes.get(key) is None:
            changes.pop(key, None)
    owner = changes.get("owner_member_id")
    if owner is not None and session.get(HouseholdMember, owner) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Onbekend gezinslid.")
    _check_visibility(account, changes, user)
    for key, value in changes.items():
        setattr(account, key, value)
    # Geen naam of nummer in het auditlog: enkel welke velden wijzigden.
    session.add(
        AuditLog(
            action="account_updated",
            entity="account",
            entity_id=account.id,
            details={"fields": sorted(changes)},
        )
    )
    session.commit()
    return next(a for a in list_accounts(session) if a.id == account_id)


@router.get("/transactions", response_model=TransactionPage)
def get_transactions(
    session: SessionDep,
    account_id: int | None = None,
    account_kind: Annotated[
        str | None, Query(description="Enkel zichtbare rekeningen van die soort")
    ] = None,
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
    if account_kind:
        try:
            filters.append(resolve_scope(session, kind=account_kind).clause())
        except ScopeError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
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
