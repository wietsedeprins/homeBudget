"""Eigen account (Sprint 12): e-mailadres, wachtwoord en tweestapsverificatie.

Gevoelige wijzigingen vragen het huidige wachtwoord; uitschakelen van tweestapsverificatie
vraagt ook een geldige code.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core import totp
from app.core.passwords import verify_password
from app.db.session import get_session
from app.models import AuditLog, User
from app.schemas.auth import Email, Password
from app.services.auth import PasswordTooWeakError, create_session, set_password
from app.services.mailer import MailNotConfiguredError
from app.services.registration import RegistrationError, normalize_email, send_verification

router = APIRouter(prefix="/account", tags=["account"])
SessionDep = Annotated[Session, Depends(get_session)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=6, max_length=20)]


class AccountOut(BaseModel):
    username: str
    email: str | None
    email_verified: bool
    two_factor_enabled: bool
    recovery_codes_left: int


class PasswordIn(BaseModel):
    password: Password


class EmailChange(BaseModel):
    email: Email
    password: Password


class PasswordChange(BaseModel):
    current_password: Password
    new_password: Password


class CodeIn(BaseModel):
    code: Code


class CodeWithPassword(BaseModel):
    code: Code
    password: Password


class TotpSetupOut(BaseModel):
    secret: str
    otpauth_uri: str


class RecoveryCodesOut(BaseModel):
    recovery_codes: list[str]


def _check_password(session: Session, user: User, password: str) -> None:
    if not verify_password(password, user.password_hash):
        session.add(AuditLog(action="confirm_failed", entity="user", entity_id=user.id))
        session.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Wachtwoord klopt niet.")


def _check_code(user: User, code: str) -> int:
    step = (
        totp.verify(totp.decrypt_secret(user.totp_secret), code, user.totp_last_step)
        if user.totp_secret
        else None
    )
    if step is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Code onjuist.")
    return step


def _me(session: Session, user: User) -> User:
    """De echte gebruiker uit de database (sessie van dit verzoek)."""
    me = session.get(User, user.id)
    if me is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Niet aangemeld.")
    return me


def _out(user: User) -> AccountOut:
    return AccountOut(
        username=user.username,
        email=user.email,
        email_verified=user.email_verified_at is not None,
        two_factor_enabled=user.two_factor_enabled,
        recovery_codes_left=len(user.recovery_codes or []),
    )


@router.get("", response_model=AccountOut)
def get_account(session: SessionDep, user: CurrentUser) -> AccountOut:
    return _out(_me(session, user))


@router.post("/email", response_model=AccountOut)
def change_email(body: EmailChange, session: SessionDep, user: CurrentUser) -> AccountOut:
    me = _me(session, user)
    _check_password(session, me, body.password)
    try:
        email = normalize_email(body.email)
    except RegistrationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    taken = session.scalar(select(User.id).where(User.email == email, User.id != me.id))
    if taken is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Dit e-mailadres is al in gebruik.")
    me.email = email
    me.email_verified_at = None
    session.add(AuditLog(action="email_changed", entity="user", entity_id=me.id))
    try:
        send_verification(session, me)
    except MailNotConfiguredError:
        pass  # adres bewaard; bevestigen kan later (opnieuw sturen)
    session.commit()
    return _out(me)


@router.post("/password", response_model=AccountOut)
def change_password(
    body: PasswordChange, response: Response, session: SessionDep, user: CurrentUser
) -> AccountOut:
    """Nieuw wachtwoord: alle sessies vervallen, deze krijgt een nieuwe."""
    from app.api.auth import _set_cookie

    me = _me(session, user)
    _check_password(session, me, body.current_password)
    try:
        set_password(session, me.username, body.new_password)
    except PasswordTooWeakError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    token = create_session(session, me)
    session.commit()
    _set_cookie(response, token)
    return _out(me)


@router.post("/2fa/setup", response_model=TotpSetupOut)
def totp_setup(body: PasswordIn, session: SessionDep, user: CurrentUser) -> TotpSetupOut:
    """Nieuw geheim (nog niet actief tot een geldige code bevestigd is)."""
    me = _me(session, user)
    _check_password(session, me, body.password)
    if me.two_factor_enabled:
        raise HTTPException(status.HTTP_409_CONFLICT, "Tweestapsverificatie staat al aan.")
    secret = totp.new_secret()
    me.totp_secret = totp.encrypt_secret(secret)
    me.totp_last_step = None
    session.commit()
    return TotpSetupOut(secret=secret, otpauth_uri=totp.provisioning_uri(secret, me.username))


@router.post("/2fa/enable", response_model=RecoveryCodesOut)
def totp_enable(body: CodeIn, session: SessionDep, user: CurrentUser) -> RecoveryCodesOut:
    me = _me(session, user)
    if me.two_factor_enabled or not me.totp_secret:
        raise HTTPException(status.HTTP_409_CONFLICT, "Start eerst de instelling.")
    me.totp_last_step = _check_code(me, body.code)
    me.totp_enabled_at = datetime.now(UTC)
    codes = totp.new_recovery_codes()
    me.recovery_codes = [totp.hash_recovery_code(c) for c in codes]
    session.add(AuditLog(action="two_factor_enabled", entity="user", entity_id=me.id))
    session.commit()
    return RecoveryCodesOut(recovery_codes=codes)


@router.post("/2fa/recovery-codes", response_model=RecoveryCodesOut)
def new_recovery_codes(
    body: CodeWithPassword, session: SessionDep, user: CurrentUser
) -> RecoveryCodesOut:
    me = _me(session, user)
    _check_password(session, me, body.password)
    me.totp_last_step = _check_code(me, body.code)
    codes = totp.new_recovery_codes()
    me.recovery_codes = [totp.hash_recovery_code(c) for c in codes]
    session.commit()
    return RecoveryCodesOut(recovery_codes=codes)


@router.post("/2fa/disable", response_model=AccountOut)
def totp_disable(body: CodeWithPassword, session: SessionDep, user: CurrentUser) -> AccountOut:
    me = _me(session, user)
    _check_password(session, me, body.password)
    if not me.two_factor_enabled:
        raise HTTPException(status.HTTP_409_CONFLICT, "Tweestapsverificatie staat niet aan.")
    _check_code(me, body.code)
    me.totp_secret = None
    me.totp_enabled_at = None
    me.totp_last_step = None
    me.recovery_codes = None
    session.add(AuditLog(action="two_factor_disabled", entity="user", entity_id=me.id))
    session.commit()
    return _out(me)
