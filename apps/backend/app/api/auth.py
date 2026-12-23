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
from app.core import totp
from app.core.config import get_settings
from app.core.ratelimit import limit_auth
from app.db.session import get_session
from app.models import Household, User
from app.schemas.auth import (
    AcceptInvitation,
    AuthStatus,
    Credentials,
    EmailIn,
    InvitationInfo,
    Message,
    Registration,
    ResetPassword,
    TokenIn,
    TotpLogin,
)
from app.services import auth_tokens
from app.services.auth import (
    PasswordTooWeakError,
    UsernameTakenError,
    authenticate,
    create_session,
    revoke_session,
    set_password,
    user_count,
)
from app.services.households import (
    HouseholdError,
    accept_invitation,
    first_household,
    invitation_household,
)
from app.services.mailer import MailNotConfiguredError, mail_enabled
from app.services.registration import (
    EmailTakenError,
    RegistrationError,
    register,
    request_password_reset,
    resend_verification,
    reset_password,
    verify_email,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])
SessionDep = Annotated[Session, Depends(get_session)]
Limited = [Depends(limit_auth)]
NEUTRAL = "Als het adres bij ons bekend is, ontvang je zo een e-mail."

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


def registration_open() -> bool:
    return get_settings().financeos_public and mail_enabled()


def _status(session: Session, user: User) -> AuthStatus:
    from app.db.tenant import set_household
    from app.services.billing import billing_state

    set_household(session, user.household_id)
    household = session.get(Household, user.household_id)
    return AuthStatus(
        setup_required=False,
        authenticated=True,
        username=user.username,
        user_id=user.id,
        household_name=household.name if household else None,
        role=user.role,  # type: ignore[arg-type]
        member_id=user.member_id,
        registration_open=registration_open(),
        email=user.email,
        email_verified=user.email_verified_at is not None,
        two_factor_enabled=user.two_factor_enabled,
        two_factor_setup_required=(
            get_settings().financeos_public and user.is_admin and not user.two_factor_enabled
        ),
        read_only=billing_state(session, user.household_id).read_only,
    )


@router.get("/status", response_model=AuthStatus)
def auth_status(
    session: Annotated[Session, Depends(get_session)],
    user: Annotated[User | None, Depends(current_user)],
) -> AuthStatus:
    if user is not None:
        return _status(session, user)
    return AuthStatus(
        setup_required=user_count(session) == 0,
        authenticated=False,
        registration_open=registration_open(),
    )


@router.post(
    "/setup", response_model=AuthStatus, status_code=status.HTTP_201_CREATED, dependencies=Limited
)
def setup(
    body: Credentials, response: Response, session: Annotated[Session, Depends(get_session)]
) -> AuthStatus:
    """Eerste gebruiker aanmaken. Kan enkel zolang er nog geen gebruiker bestaat."""
    # Lock zodat twee gelijktijdige aanvragen niet allebei een eerste gebruiker maken.
    session.connection().exec_driver_sql("LOCK TABLE users IN EXCLUSIVE MODE")
    if user_count(session) > 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "Er bestaat al een gebruiker.")
    try:
        household = first_household(session)
        user, _ = set_password(
            session, body.username, body.password, household_id=household.id, role="admin"
        )
    except PasswordTooWeakError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    token = create_session(session, user)
    session.commit()
    _set_cookie(response, token)
    logger.info("Eerste gebruiker aangemaakt (id=%s)", user.id)
    return _status(session, user)


@router.post("/login", response_model=AuthStatus, dependencies=Limited)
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
    if get_settings().financeos_public and user.email and user.email_verified_at is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Bevestig eerst je e-mailadres via de link in je mailbox.",
        )
    if user.two_factor_enabled:
        challenge = auth_tokens.issue(session, user, "totp_login")
        session.commit()
        return AuthStatus(
            setup_required=False,
            authenticated=False,
            two_factor_pending=True,
            challenge=challenge,
            registration_open=registration_open(),
        )
    token = create_session(session, user)
    session.commit()
    _set_cookie(response, token)
    return _status(session, user)


@router.post("/login/totp", response_model=AuthStatus, dependencies=Limited)
def login_totp(body: TotpLogin, response: Response, session: SessionDep) -> AuthStatus:
    """Tweede stap: code uit de authenticator-app of een herstelcode."""
    invalid = HTTPException(status.HTTP_401_UNAUTHORIZED, "Code onjuist of verlopen.")
    record = auth_tokens.find(session, body.challenge, "totp_login")
    user = session.get(User, record.user_id) if record else None
    if record is None or user is None or not user.totp_secret:
        raise invalid
    step = totp.verify(totp.decrypt_secret(user.totp_secret), body.code, user.totp_last_step)
    if step is not None:
        user.totp_last_step = step
    else:
        hashed = totp.hash_recovery_code(body.code)
        codes = list(user.recovery_codes or [])
        if hashed not in codes:
            record.attempts += 1
            session.commit()
            raise invalid
        codes.remove(hashed)
        user.recovery_codes = codes
        logger.info("Herstelcode gebruikt (gebruiker %s)", user.id)
    auth_tokens.use(record)
    token = create_session(session, user)
    session.commit()
    _set_cookie(response, token)
    return _status(session, user)


# --- Registratie en herstel (Sprint 12) ----------------------------------------------------


def _mail_error(exc: MailNotConfiguredError) -> HTTPException:
    return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc))


@router.post(
    "/register", response_model=Message, status_code=status.HTTP_201_CREATED, dependencies=Limited
)
def register_household(body: Registration, session: SessionDep) -> Message:
    """Nieuw gezin met jezelf als beheerder; daarna je e-mailadres bevestigen."""
    if not registration_open():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Registreren is niet mogelijk.")
    if not body.accept_terms:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Aanvaard de voorwaarden en de privacyverklaring om verder te gaan.",
        )
    message = Message(message="Bevestig je e-mailadres via de link die we je stuurden.")
    try:
        user = register(session, body.household_name, body.username, body.email, body.password)
    except EmailTakenError:
        session.rollback()
        return message  # niet verraden dat het adres al bestaat
    except UsernameTakenError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except (PasswordTooWeakError, RegistrationError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except MailNotConfiguredError as exc:
        session.rollback()
        raise _mail_error(exc) from exc
    session.commit()
    logger.info("Nieuw gezin geregistreerd (gebruiker %s)", user.id)
    return message


@router.post("/verify-email", response_model=Message, dependencies=Limited)
def confirm_email(body: TokenIn, session: SessionDep) -> Message:
    try:
        verify_email(session, body.token)
    except RegistrationError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    session.commit()
    return Message(message="Je e-mailadres is bevestigd. Je kunt je nu aanmelden.")


@router.post("/resend-verification", response_model=Message, dependencies=Limited)
def resend(body: EmailIn, session: SessionDep) -> Message:
    try:
        resend_verification(session, body.email)
    except MailNotConfiguredError as exc:
        raise _mail_error(exc) from exc
    session.commit()
    return Message(message=NEUTRAL)


@router.post("/forgot-password", response_model=Message, dependencies=Limited)
def forgot_password(body: EmailIn, session: SessionDep) -> Message:
    if not mail_enabled():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Wachtwoordherstel per e-mail is niet ingesteld; vraag de beheerder "
            "(python -m app.cli set-password).",
        )
    try:
        request_password_reset(session, body.email)
    except MailNotConfiguredError as exc:
        raise _mail_error(exc) from exc
    session.commit()
    return Message(message=NEUTRAL)


@router.post("/reset-password", response_model=Message, dependencies=Limited)
def new_password(body: ResetPassword, session: SessionDep) -> Message:
    try:
        reset_password(session, body.token, body.password)
    except RegistrationError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except PasswordTooWeakError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    session.commit()
    return Message(message="Je wachtwoord is gewijzigd. Meld je opnieuw aan.")


@router.get("/invitation", response_model=InvitationInfo, dependencies=Limited)
def invitation_info(
    token: str, session: Annotated[Session, Depends(get_session)]
) -> InvitationInfo:
    """Naam van het gezin en de rol van een uitnodiging (geen andere gegevens)."""
    try:
        household, role = invitation_household(session, token)
    except HouseholdError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    return InvitationInfo(household_name=household.name, role=role)  # type: ignore[arg-type]


@router.post(
    "/accept-invitation",
    response_model=AuthStatus,
    status_code=status.HTTP_201_CREATED,
    dependencies=Limited,
)
def accept(
    body: AcceptInvitation, response: Response, session: Annotated[Session, Depends(get_session)]
) -> AuthStatus:
    """Account aanmaken via een uitnodiging en meteen aanmelden."""
    try:
        user, token = accept_invitation(session, body.token, body.username, body.password)
    except HouseholdError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except UsernameTakenError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except PasswordTooWeakError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    session.commit()
    _set_cookie(response, token)
    logger.info("Gebruiker via uitnodiging aangemaakt (id=%s)", user.id)
    return _status(session, user)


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
