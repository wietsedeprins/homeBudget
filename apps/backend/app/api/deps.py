"""Gedeelde dependencies: elke route buiten /health en /auth vereist een geldige sessie."""

from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.models import User
from app.services.auth import user_for_token

SESSION_COOKIE = "financeos_session"


def current_user(
    session: Annotated[Session, Depends(get_session)],
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> User | None:
    if not token:
        return None
    return user_for_token(session, token)


def require_user(user: Annotated[User | None, Depends(current_user)]) -> User:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Niet aangemeld.")
    return user
