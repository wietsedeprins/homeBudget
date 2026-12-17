"""Gebruikers en sessies. Eén lokale gebruiker is voldoende; meerdere zijn mogelijk."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.passwords import (
    MIN_PASSWORD_LENGTH,
    burn_time,
    hash_password,
    new_session_token,
    token_hash,
    verify_password,
)
from app.models import AuditLog, User, UserSession


class PasswordTooWeakError(ValueError):
    pass


def validate_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise PasswordTooWeakError(
            f"Het wachtwoord moet minstens {MIN_PASSWORD_LENGTH} tekens bevatten."
        )


def user_count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(User)) or 0


def set_password(session: Session, username: str, password: str) -> tuple[User, bool]:
    """Maakt de gebruiker aan of zet een nieuw wachtwoord; bestaande sessies vervallen.

    Geeft ``(user, created)`` terug. Commit niet.
    """
    validate_password(password)
    user = session.scalar(select(User).where(User.username == username))
    created = user is None
    if user is None:
        user = User(username=username, password_hash=hash_password(password))
        session.add(user)
        session.flush()
    else:
        user.password_hash = hash_password(password)
        session.execute(delete(UserSession).where(UserSession.user_id == user.id))
    session.add(
        AuditLog(
            action="user_created" if created else "password_changed",
            entity="user",
            entity_id=user.id,
            details={},
        )
    )
    return user, created


def authenticate(session: Session, username: str, password: str) -> User | None:
    user = session.scalar(select(User).where(User.username == username))
    if user is None:
        burn_time(password)
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def create_session(session: Session, user: User) -> str:
    """Nieuwe sessie; geeft het token terug (enkel de hash wordt bewaard). Commit niet."""
    now = datetime.now(UTC)
    token = new_session_token()
    session.execute(delete(UserSession).where(UserSession.expires_at < now))
    session.add(
        UserSession(
            user_id=user.id,
            token_hash=token_hash(token),
            expires_at=now + timedelta(hours=get_settings().financeos_session_hours),
        )
    )
    user.last_login_at = now
    return token


def user_for_token(session: Session, token: str) -> User | None:
    row = session.scalar(
        select(UserSession).where(
            UserSession.token_hash == token_hash(token),
            UserSession.expires_at > datetime.now(UTC),
        )
    )
    return session.get(User, row.user_id) if row else None


def revoke_session(session: Session, token: str) -> None:
    session.execute(delete(UserSession).where(UserSession.token_hash == token_hash(token)))
