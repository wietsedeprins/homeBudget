"""Publieke registratie, e-mailverificatie en wachtwoordherstel (Sprint 12).

- Registreren maakt een nieuw gezin met de registrant als beheerder (met proefperiode als
  abonnementen aan staan). Aanmelden kan pas na het bevestigen van het e-mailadres.
- Antwoorden verraden niet of een e-mailadres bekend is (geen accountopsporing).
- E-mails bevatten enkel een eenmalige link, nooit financiële gegevens.
"""

import re
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import User
from app.services import auth_tokens
from app.services.auth import UsernameTakenError, set_password, validate_password
from app.services.billing import start_trial
from app.services.households import create_household
from app.services.mailer import send_mail

EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")


class RegistrationError(ValueError):
    """Veilige Nederlandse boodschap."""


class EmailTakenError(RegistrationError):
    pass


def normalize_email(value: str) -> str:
    email = value.strip().lower()
    if len(email) > 254 or not EMAIL.match(email):
        raise RegistrationError("Ongeldig e-mailadres.")
    return email


def _link(path: str, token: str) -> str:
    return f"{get_settings().public_base_url}{path}?token={token}"


def send_verification(session: Session, user: User) -> None:
    """Nieuwe verificatielink sturen. Commit niet (de mail vertrekt wel meteen)."""
    if not user.email:
        return
    token = auth_tokens.issue(session, user, "verify_email")
    send_mail(
        user.email,
        "Bevestig je e-mailadres voor FinanceOS",
        "Hallo,\n\n"
        "Bevestig je e-mailadres via deze link (2 dagen geldig):\n"
        f"{_link('/e-mail-bevestigen', token)}\n\n"
        "Heb je geen account aangemaakt? Dan mag je deze e-mail negeren.\n\n"
        "FinanceOS – vraagt nooit je bankcodes.",
    )


def register(
    session: Session, household_name: str, username: str, email: str, password: str
) -> User:
    """Nieuw gezin + beheerder (e-mail nog niet bevestigd). Commit niet."""
    email = normalize_email(email)
    validate_password(password)
    if session.scalar(select(User.id).where(User.username == username)) is not None:
        raise UsernameTakenError("Die gebruikersnaam is al in gebruik.")
    if session.scalar(select(User.id).where(User.email == email)) is not None:
        raise EmailTakenError("e-mail bestaat")  # de API antwoordt neutraal
    household = create_household(session, household_name)
    user, _ = set_password(session, username, password, household.id, "admin")
    user.email = email
    start_trial(session, household.id)
    session.flush()
    send_verification(session, user)
    return user


def verify_email(session: Session, token: str) -> User:
    record = auth_tokens.find(session, token, "verify_email")
    user = session.get(User, record.user_id) if record else None
    if record is None or user is None:
        raise RegistrationError("Deze link is ongeldig of verlopen. Vraag een nieuwe aan.")
    auth_tokens.use(record)
    user.email_verified_at = datetime.now(UTC)
    return user


def resend_verification(session: Session, email: str) -> None:
    try:
        email = normalize_email(email)
    except RegistrationError:
        return
    user = session.scalar(select(User).where(User.email == email))
    if user is not None and user.email_verified_at is None:
        send_verification(session, user)


def request_password_reset(session: Session, email: str) -> None:
    """Herstellink sturen als het adres bekend en bevestigd is; anders niets (neutraal)."""
    try:
        email = normalize_email(email)
    except RegistrationError:
        return
    user = session.scalar(select(User).where(User.email == email))
    if user is None:
        return
    token = auth_tokens.issue(session, user, "reset_password")
    send_mail(
        email,
        "Nieuw wachtwoord voor FinanceOS",
        "Hallo,\n\n"
        "Kies een nieuw wachtwoord via deze link (1 uur geldig):\n"
        f"{_link('/wachtwoord-herstellen', token)}\n\n"
        "Heb je dit niet gevraagd? Negeer dan deze e-mail; je wachtwoord blijft ongewijzigd.",
    )


def reset_password(session: Session, token: str, password: str) -> User:
    """Nieuw wachtwoord; alle sessies vervallen. Bevestigt ook het e-mailadres. Commit niet."""
    record = auth_tokens.find(session, token, "reset_password")
    user = session.get(User, record.user_id) if record else None
    if record is None or user is None:
        raise RegistrationError("Deze link is ongeldig of verlopen. Vraag een nieuwe aan.")
    validate_password(password)
    auth_tokens.use(record)
    set_password(session, user.username, password)
    if user.email_verified_at is None:
        user.email_verified_at = datetime.now(UTC)
    return user
