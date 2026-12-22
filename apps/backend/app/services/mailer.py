"""E-mail versturen (verificatie, wachtwoordherstel). Nooit wachtwoorden of financiële gegevens
in e-mails; enkel een eenmalige link. Inhoud wordt niet gelogd.

``FINANCEOS_MAIL_BACKEND``: ``smtp`` (productie), ``console`` (ontwikkeling: toont de mail
op stderr, geweigerd in productie), ``memory`` (tests: ``OUTBOX``) of ``none``.
"""

import logging
import smtplib
import ssl
import sys
from dataclasses import dataclass
from email.message import EmailMessage

from app.core.config import get_settings
from app.core.safe_logging import describe

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    body: str


OUTBOX: list[Mail] = []


class MailNotConfiguredError(RuntimeError):
    pass


def mail_enabled() -> bool:
    backend = get_settings().financeos_mail_backend
    return backend in ("smtp", "console", "memory")


def send_mail(to: str, subject: str, body: str) -> None:
    settings = get_settings()
    backend = settings.financeos_mail_backend
    mail = Mail(to, subject, body)
    if backend == "memory":
        OUTBOX.append(mail)
        return
    if backend == "console":
        if settings.financeos_env == "production":
            raise MailNotConfiguredError("De console-mail is niet toegestaan in productie.")
        print(f"--- e-mail aan {to}: {subject}\n{body}\n---", file=sys.stderr)
        return
    if backend != "smtp" or not settings.financeos_smtp_host:
        raise MailNotConfiguredError("Er is geen mailserver ingesteld (FINANCEOS_SMTP_HOST).")
    message = EmailMessage()
    message["From"] = settings.financeos_mail_from or settings.financeos_smtp_user
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        with smtplib.SMTP(
            settings.financeos_smtp_host, settings.financeos_smtp_port, timeout=20
        ) as smtp:
            if settings.financeos_smtp_starttls:
                smtp.starttls(context=ssl.create_default_context())
            if settings.financeos_smtp_user:
                smtp.login(
                    settings.financeos_smtp_user,
                    settings.financeos_smtp_password.get_secret_value(),
                )
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        logger.warning("E-mail versturen mislukt: %s", describe(exc))
        raise MailNotConfiguredError("De e-mail kon niet verstuurd worden.") from exc
