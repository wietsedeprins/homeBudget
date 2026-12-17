"""Aanmelden op de webinterface.

Sessie via een HttpOnly-cookie met SameSite=Strict. Na herhaalde mislukte pogingen wordt een
gebruikersnaam tijdelijk geblokkeerd. Wachtwoorden en tokens worden nooit gelogd.
"""

import logging
import threading
import time
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import SESSION_COOKIE, current_user
from app.core.config import get_settings
from app.db.session import get_session
from app.models import User
from app.schemas.auth import AuthStatus, Credentials
from app.services.auth import (
    PasswordTooWeakError,
    authenticate,
    create_session,
    revoke_session,
    set_password,
    user_count,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

MAX_FAILURES = 5
LOCKOUT_SECONDS = 60


class _Throttle:
    """Eenvoudige bescherming tegen raden: na ``MAX_FAILURES`` fouten een minuut blokkeren."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state: dict[str, tuple[int, float]] = {}

    def locked(self, key: str) -> bool:
        with self._lock:
            count, until = self._state.get(key, (0, 0.0))
            return count >= MAX_FAILURES and time.monotonic() < until

    def fail(self, key: str) -> None:
        with self._lock:
            count, until = self._state.get(key, (0, 0.0))
            if count >= MAX_FAILURES and time.monotonic() >= until:
                count = 0
            count += 1
            self._state[key] = (count, time.monotonic() + LOCKOUT_SECONDS)

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._state.clear()
            else:
                self._state.pop(key, None)


throttle = _Throttle()


def _set_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.financeos_session_hours * 3600,
        httponly=True,
        secure=settings.financeos_cookie_secure,
        samesite="strict",
        path="/",
    )


@router.get("/status", response_model=AuthStatus)
def auth_status(
    session: Annotated[Session, Depends(get_session)],
    user: Annotated[User | None, Depends(current_user)],
) -> AuthStatus:
    return AuthStatus(
        setup_required=user_count(session) == 0,
        authenticated=user is not None,
        username=user.username if user else None,
    )


@router.post("/setup", response_model=AuthStatus, status_code=status.HTTP_201_CREATED)
def setup(
    body: Credentials, response: Response, session: Annotated[Session, Depends(get_session)]
) -> AuthStatus:
    """Eerste gebruiker aanmaken. Kan enkel zolang er nog geen gebruiker bestaat."""
    # Lock zodat twee gelijktijdige aanvragen niet allebei een eerste gebruiker maken.
    session.connection().exec_driver_sql("LOCK TABLE users IN EXCLUSIVE MODE")
    if user_count(session) > 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "Er bestaat al een gebruiker.")
    try:
        user, _ = set_password(session, body.username, body.password)
    except PasswordTooWeakError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    token = create_session(session, user)
    session.commit()
    _set_cookie(response, token)
    logger.info("Eerste gebruiker aangemaakt (id=%s)", user.id)
    return AuthStatus(setup_required=False, authenticated=True, username=user.username)


@router.post("/login", response_model=AuthStatus)
def login(
    body: Credentials, response: Response, session: Annotated[Session, Depends(get_session)]
) -> AuthStatus:
    key = body.username.casefold()
    if throttle.locked(key):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Te veel mislukte pogingen. Probeer het over een minuut opnieuw.",
        )
    user = authenticate(session, body.username, body.password)
    if user is None:
        throttle.fail(key)
        logger.info("Mislukte aanmelding")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Gebruikersnaam of wachtwoord onjuist.")
    throttle.reset(key)
    token = create_session(session, user)
    session.commit()
    _set_cookie(response, token)
    return AuthStatus(setup_required=False, authenticated=True, username=user.username)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    session: Annotated[Session, Depends(get_session)],
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> Response:
    if token:
        revoke_session(session, token)
        session.commit()
    response.status_code = status.HTTP_204_NO_CONTENT
    response.delete_cookie(SESSION_COOKIE, path="/", samesite="strict", httponly=True)
    return response
