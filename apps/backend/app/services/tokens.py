"""API-tokens voor de MCP-server: aanmaken (eenmalig tonen), opzoeken, intrekken."""

import secrets
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.passwords import token_hash
from app.db.tenant import set_household
from app.models import ApiToken, AuditLog, User

TOKEN_PREFIX = "fos_"  # noqa: S105 – herkenbaar voorvoegsel, geen geheim


class TokenExistsError(ValueError):
    pass


def create_token(session: Session, name: str, user: User) -> str:
    """Maakt een token aan voor ``user`` (Claude ziet wat die gebruiker ziet) en geeft de waarde
    terug; die wordt nergens bewaard. Commit niet."""
    set_household(session, user.household_id)
    existing = session.scalar(
        select(ApiToken).where(ApiToken.household_id == user.household_id, ApiToken.name == name)
    )
    if existing is not None and existing.revoked_at is None:
        raise TokenExistsError(f"Er bestaat al een actief token met de naam '{name}'.")
    if existing is not None:
        session.delete(existing)
        session.flush()
    value = TOKEN_PREFIX + secrets.token_urlsafe(32)
    token = ApiToken(
        household_id=user.household_id,
        user_id=user.id,
        name=name,
        token_hash=token_hash(value),
        prefix=value[:10],
    )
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


def revoke_token(session: Session, name: str, household_id: int) -> bool:
    set_household(session, household_id)
    token = session.scalar(
        select(ApiToken).where(
            ApiToken.household_id == household_id,
            ApiToken.name == name,
            ApiToken.revoked_at.is_(None),
        )
    )
    if token is None:
        return False
    token.revoked_at = datetime.now(UTC)
    session.add(AuditLog(action="api_token_revoked", entity="api_token", entity_id=token.id))
    return True


def list_tokens(session: Session, household_id: int) -> list[ApiToken]:
    return list(
        session.scalars(
            select(ApiToken)
            .where(ApiToken.household_id == household_id)
            .order_by(ApiToken.created_at)
        )
    )
