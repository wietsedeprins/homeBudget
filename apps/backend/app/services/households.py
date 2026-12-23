"""Gezinnen, gebruikers van een gezin en uitnodigingen (Sprint 11).

Een nieuw gezin krijgt de standaardcategorieën en -regels (sjablonen uit migratie 0010) en
eigen instellingen; gegevens van andere gezinnen zijn onzichtbaar (Row Level Security).
Uitnodigingen zijn eenmalige links: enkel de hash van het token wordt bewaard.
"""

import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.passwords import token_hash
from app.db.tenant import set_household
from app.models import (
    ROLES,
    ApiToken,
    AuditLog,
    CategorizationRule,
    Category,
    Household,
    HouseholdMember,
    HouseholdSettings,
    Invitation,
    User,
    UserSession,
    category_templates,
    rule_templates,
)
from app.services.auth import (
    UsernameTakenError,
    create_session,
    set_password,
    validate_password,
)

INVITE_DAYS = 7
INVITE_PREFIX = "inv_"


class HouseholdError(ValueError):
    """Fout met een veilige, Nederlandse boodschap (zonder gegevens)."""


def create_household(session: Session, name: str) -> Household:
    """Nieuw gezin met standaardcategorieën, -regels en instellingen. Commit niet."""
    household = Household(name=name.strip() or "Gezin")
    session.add(household)
    session.flush()
    set_household(session, household.id)
    seed_household(session)
    return household


def seed_household(session: Session) -> None:
    """Standaardcategorieën en -regels voor het gezin van de sessie (idempotent)."""
    if session.scalar(select(func.count()).select_from(Category)):
        return
    ids: dict[str, int] = {}
    for name, kind, color in session.execute(select(category_templates)).all():
        category = Category(name=name, kind=kind, color=color, is_system=True)
        session.add(category)
        session.flush()
        ids[name] = category.id
    for category, field, match_type, pattern, sign in session.execute(select(rule_templates)):
        if category in ids:
            session.add(
                CategorizationRule(
                    category_id=ids[category],
                    field=field,
                    match_type=match_type,
                    pattern=pattern,
                    amount_sign=sign,
                    priority=10,
                    is_system=True,
                )
            )
    if session.scalar(select(HouseholdSettings)) is None:
        session.add(HouseholdSettings(split_mode="equal"))
    session.flush()


def first_household(session: Session) -> Household:
    """Gezin voor de allereerste gebruiker (gezin 1 uit de migratie, anders een nieuw)."""
    household = session.scalar(select(Household).order_by(Household.id).limit(1))
    return household or create_household(session, "Mijn gezin")


def household_settings(session: Session) -> HouseholdSettings:
    """Instellingen van het gezin van de sessie (wordt aangemaakt als ze ontbreken)."""
    settings = session.scalar(select(HouseholdSettings))
    if settings is None:
        settings = HouseholdSettings(split_mode="equal")
        session.add(settings)
        session.flush()
    return settings


# --- Gebruikers van een gezin -------------------------------------------------------------


def list_users(session: Session, household_id: int) -> list[User]:
    return list(
        session.scalars(
            select(User).where(User.household_id == household_id).order_by(User.username)
        )
    )


def _admins(session: Session, household_id: int) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(User)
            .where(User.household_id == household_id, User.role == "admin")
        )
        or 0
    )


def _user_in_household(session: Session, household_id: int, user_id: int) -> User:
    user = session.get(User, user_id)
    if user is None or user.household_id != household_id:
        raise HouseholdError("Onbekende gebruiker.")
    return user


def update_user(
    session: Session,
    actor: User,
    user_id: int,
    *,
    role: str | None = None,
    member_id: int | None | bool = False,
) -> User:
    """Rol of gekoppeld gezinslid wijzigen (enkel beheerders). ``member_id=False``: ongewijzigd.

    Commit niet.
    """
    user = _user_in_household(session, actor.household_id, user_id)
    if role is not None:
        if role not in ROLES:
            raise HouseholdError("Onbekende rol.")
        if user.role == "admin" and role != "admin" and _admins(session, user.household_id) <= 1:
            raise HouseholdError("Het gezin heeft minstens één beheerder nodig.")
        user.role = role
    if member_id is not False:
        if member_id is not None:
            # RLS: enkel gezinsleden van dit gezin zijn zichtbaar.
            if session.get(HouseholdMember, member_id) is None:
                raise HouseholdError("Onbekend gezinslid.")
            taken = session.scalar(
                select(User.id).where(User.member_id == member_id, User.id != user.id)
            )
            if taken is not None:
                raise HouseholdError("Dat gezinslid is al aan een andere gebruiker gekoppeld.")
        user.member_id = member_id  # type: ignore[assignment]
    session.add(AuditLog(action="user_updated", entity="user", entity_id=user.id, details={}))
    return user


def remove_user(session: Session, actor: User, user_id: int) -> None:
    """Gebruiker uit het gezin verwijderen (niet zichzelf, niet de laatste beheerder)."""
    user = _user_in_household(session, actor.household_id, user_id)
    if user.id == actor.id:
        raise HouseholdError("Je kunt jezelf niet verwijderen.")
    if user.role == "admin" and _admins(session, user.household_id) <= 1:
        raise HouseholdError("Het gezin heeft minstens één beheerder nodig.")
    session.query(UserSession).filter(UserSession.user_id == user.id).delete()
    session.query(ApiToken).filter(ApiToken.user_id == user.id).delete()
    session.delete(user)
    session.add(AuditLog(action="user_removed", entity="user", entity_id=user_id, details={}))


# --- Uitnodigingen ------------------------------------------------------------------------


def create_invitation(session: Session, actor: User, role: str = "member") -> str:
    """Eenmalige uitnodiging (7 dagen geldig); geeft het token terug. Commit niet."""
    if role not in ROLES:
        raise HouseholdError("Onbekende rol.")
    from app.services.billing import user_limit_error

    limit = user_limit_error(session, actor.household_id, pending_invitations=True)
    if limit:
        raise HouseholdError(limit)
    value = INVITE_PREFIX + secrets.token_urlsafe(32)
    invitation = Invitation(
        household_id=actor.household_id,
        token_hash=token_hash(value),
        role=role,
        created_by=actor.id,
        expires_at=datetime.now(UTC) + timedelta(days=INVITE_DAYS),
    )
    session.add(invitation)
    session.flush()
    session.add(AuditLog(action="invitation_created", entity="invitation", entity_id=invitation.id))
    return value


def list_invitations(session: Session, household_id: int) -> list[Invitation]:
    return list(
        session.scalars(
            select(Invitation)
            .where(
                Invitation.household_id == household_id,
                Invitation.accepted_at.is_(None),
                Invitation.expires_at > datetime.now(UTC),
            )
            .order_by(Invitation.created_at)
        )
    )


def revoke_invitation(session: Session, household_id: int, invitation_id: int) -> None:
    invitation = session.get(Invitation, invitation_id)
    if invitation is None or invitation.household_id != household_id:
        raise HouseholdError("Onbekende uitnodiging.")
    session.delete(invitation)


def _open_invitation(session: Session, value: str) -> Invitation:
    invitation = (
        session.scalar(
            select(Invitation).where(Invitation.token_hash == token_hash(value)).with_for_update()
        )
        if value.startswith(INVITE_PREFIX)
        else None
    )
    if (
        invitation is None
        or invitation.accepted_at is not None
        or invitation.expires_at <= datetime.now(UTC)
    ):
        raise HouseholdError("Deze uitnodiging is ongeldig of verlopen.")
    return invitation


def invitation_household(session: Session, value: str) -> tuple[Household, str]:
    """Gezin en rol tonen vóór aanvaarden (geen andere gegevens)."""
    invitation = _open_invitation(session, value)
    household = session.get(Household, invitation.household_id)
    if household is None:
        raise HouseholdError("Deze uitnodiging is ongeldig of verlopen.")
    return household, invitation.role


def accept_invitation(
    session: Session, value: str, username: str, password: str
) -> tuple[User, str]:
    """Nieuwe gebruiker in het gezin van de uitnodiging; geeft (gebruiker, sessietoken).

    Commit niet.
    """
    invitation = _open_invitation(session, value)
    validate_password(password)
    from app.services.billing import user_limit_error

    set_household(session, invitation.household_id)
    limit = user_limit_error(session, invitation.household_id, pending_invitations=False)
    if limit:
        raise HouseholdError(limit)
    if session.scalar(select(User.id).where(User.username == username)) is not None:
        raise UsernameTakenError("Die gebruikersnaam is al in gebruik.")
    user, _ = set_password(
        session, username, password, household_id=invitation.household_id, role=invitation.role
    )
    invitation.accepted_at = datetime.now(UTC)
    return user, create_session(session, user)
