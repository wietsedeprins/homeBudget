"""Gedeelde dependencies: elke route buiten /health en /auth vereist een geldige sessie;
``/mcp`` vereist een API-token."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.models import ApiToken, User
from app.services.auth import user_for_token
from app.services.tokens import find_active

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


def require_mcp_token(
    session: Annotated[Session, Depends(get_session)],
    authorization: Annotated[str | None, Header()] = None,
) -> ApiToken:
    """Bearer-token van de MCP-server; geeft enkel toegang tot de read-only ``/mcp``-routes."""
    scheme, _, value = (authorization or "").partition(" ")
    token = find_active(session, value.strip()) if scheme.lower() == "bearer" else None
    if token is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Ongeldig of ingetrokken API-token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token.last_used_at = datetime.now(UTC)
    session.commit()
    return token
