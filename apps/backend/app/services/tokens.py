"""API-tokens voor de MCP-server: aanmaken (eenmalig tonen), opzoeken, intrekken."""

import secrets
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.passwords import token_hash
from app.models import ApiToken, AuditLog

TOKEN_PREFIX = "fos_"  # noqa: S105 – herkenbaar voorvoegsel, geen geheim


class TokenExistsError(ValueError):
    pass


def create_token(session: Session, name: str) -> str:
    """Maakt een token aan en geeft de waarde terug; die wordt nergens bewaard. Commit niet."""
    existing = session.scalar(select(ApiToken).where(ApiToken.name == name))
    if existing is not None and existing.revoked_at is None:
        raise TokenExistsError(f"Er bestaat al een actief token met de naam '{name}'.")
    if existing is not None:
        session.delete(existing)
        session.flush()
    value = TOKEN_PREFIX + secrets.token_urlsafe(32)
    token = ApiToken(name=name, token_hash=token_hash(value), prefix=value[:10])
    session.add(token)
    session.flush()
    session.add(AuditLog(action="api_token_created", entity="api_token", entity_id=token.id))
    return value


def find_active(session: Session, value: str) -> ApiToken | None:
    if not value.startswith(TOKEN_PREFIX):
        return None
    return session.scalar(
        select(ApiToken).where(
            ApiToken.token_hash == token_hash(value), ApiToken.revoked_at.is_(None)
        )
    )


def revoke_token(session: Session, name: str) -> bool:
    token = session.scalar(
        select(ApiToken).where(ApiToken.name == name, ApiToken.revoked_at.is_(None))
    )
    if token is None:
        return False
    token.revoked_at = datetime.now(UTC)
    session.add(AuditLog(action="api_token_revoked", entity="api_token", entity_id=token.id))
    return True


def list_tokens(session: Session) -> list[ApiToken]:
    return list(session.scalars(select(ApiToken).order_by(ApiToken.created_at)))
