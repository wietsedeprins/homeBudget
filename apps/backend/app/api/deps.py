"""Gedeelde dependencies: elke route buiten /health en /auth vereist een geldige sessie;
``/mcp`` vereist een API-token.

Aanmelden koppelt de databasesessie van het verzoek aan het gezin van de gebruiker (Row Level
Security) en aan de gebruiker als *kijker* (privé-rekeningen van anderen blijven verborgen).
FastAPI hergebruikt per verzoek dezelfde ``get_session``, dus ook de route zelf werkt in die
context.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.db.tenant import Viewer, set_household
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


def require_user(
    session: Annotated[Session, Depends(get_session)],
    user: Annotated[User | None, Depends(current_user)],
) -> User:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Niet aangemeld.")
    set_household(session, user.household_id, Viewer(user.id, user.member_id))
    return user


def require_admin(user: Annotated[User, Depends(require_user)]) -> User:
    """Beheer van het gezin (uitnodigen, rollen, gegevens wissen): enkel beheerders."""
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Enkel een beheerder van het gezin.")
    return user


CurrentUser = Annotated[User, Depends(require_user)]
AdminUser = Annotated[User, Depends(require_admin)]


def require_mcp_token(
    session: Annotated[Session, Depends(get_session)],
    authorization: Annotated[str | None, Header()] = None,
) -> ApiToken:
    """Bearer-token van de MCP-server; geeft enkel toegang tot de read-only ``/mcp``-routes,
    met de gegevens die de gebruiker van het token mag zien."""
    scheme, _, value = (authorization or "").partition(" ")
    token = find_active(session, value.strip()) if scheme.lower() == "bearer" else None
    if token is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Ongeldig of ingetrokken API-token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token.last_used_at = datetime.now(UTC)
    owner = session.get(User, token.user_id) if token.user_id is not None else None
    session.commit()
    set_household(
        session,
        token.household_id,
        Viewer(owner.id if owner else None, owner.member_id if owner else None),
    )
    return token
