"""Eenmalige tokens (e-mailverificatie, wachtwoordherstel, tweede aanmeldstap).

Enkel de SHA-256-hash wordt bewaard; een token vervalt, werkt één keer en een nieuw token
voor hetzelfde doel maakt de vorige ongeldig.
"""

import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.passwords import token_hash
from app.models import AuthToken, User

LIFETIME = {
    "verify_email": timedelta(days=2),
    "reset_password": timedelta(hours=1),
    "totp_login": timedelta(minutes=5),
}
PREFIX = {"verify_email": "ver_", "reset_password": "rst_", "totp_login": "tfa_"}
MAX_ATTEMPTS = 5


def issue(session: Session, user: User, purpose: str) -> str:
    """Nieuw token (vorige van hetzelfde doel vervallen). Commit niet."""
    session.execute(
        delete(AuthToken).where(AuthToken.user_id == user.id, AuthToken.purpose == purpose)
    )
    value = PREFIX[purpose] + secrets.token_urlsafe(32)
    session.add(
        AuthToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=token_hash(value),
            expires_at=datetime.now(UTC) + LIFETIME[purpose],
        )
    )
    session.flush()
    return value


def find(session: Session, value: str, purpose: str) -> AuthToken | None:
    """Geldig, ongebruikt token van dit doel (met rijvergrendeling), anders None."""
    if not value.startswith(PREFIX[purpose]):
        return None
    token = session.scalar(
        select(AuthToken)
        .where(AuthToken.token_hash == token_hash(value), AuthToken.purpose == purpose)
        .with_for_update()
    )
    if (
        token is None
        or token.used_at is not None
        or token.expires_at <= datetime.now(UTC)
        or token.attempts >= MAX_ATTEMPTS
    ):
        return None
    return token


def use(token: AuthToken) -> None:
    token.used_at = datetime.now(UTC)
