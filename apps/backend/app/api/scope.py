"""Gemeenschappelijke queryparameters voor de rekeningkeuze."""

from typing import Annotated

from fastapi import Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.analytics.scope import AccountScope, ScopeError, resolve_scope
from app.db.session import get_session


def account_scope(
    session: Annotated[Session, Depends(get_session)],
    account_id: Annotated[
        list[int] | None, Query(description="Een of meer rekening-id's (herhaalbaar)")
    ] = None,
    account_kind: Annotated[
        str | None, Query(description="checking | savings | joint | other")
    ] = None,
) -> AccountScope:
    try:
        return resolve_scope(session, account_id, account_kind)
    except ScopeError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc


ScopeDep = Annotated[AccountScope, Depends(account_scope)]


def optional_account_scope(
    session: Annotated[Session, Depends(get_session)],
    account_id: Annotated[list[int] | None, Query()] = None,
    account_kind: Annotated[str | None, Query()] = None,
) -> AccountScope | None:
    """Zoals ``account_scope``, maar zonder keuze geen filter (ook verborgen rekeningen)."""
    if not account_id and not account_kind:
        return None
    return account_scope(session, account_id, account_kind)


OptionalScopeDep = Annotated[AccountScope | None, Depends(optional_account_scope)]
