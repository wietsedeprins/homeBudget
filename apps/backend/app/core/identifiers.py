"""Pseudonieme identificatie van rekeningnummers.

IBAN's worden niet voluit opgeslagen. Voor herkenning (welke rekening, welke tegenpartij)
bewaren we een HMAC-SHA256 met ``FINANCEOS_SECRET_KEY``; voor weergave enkel de gemaskeerde vorm.
Een gewone SHA-256 volstaat niet: Belgische IBAN's zijn te raden door alle combinaties te hashen.
"""

import hashlib
import hmac
import re

from app.core.config import get_settings


class MissingSecretKeyError(RuntimeError):
    pass


def normalize_iban(iban: str) -> str:
    return re.sub(r"\s+", "", iban or "").upper()


def iban_hmac(iban: str, key: str | None = None) -> str:
    secret = key if key is not None else get_settings().financeos_secret_key.get_secret_value()
    if not secret:
        raise MissingSecretKeyError("FINANCEOS_SECRET_KEY is niet ingesteld")
    return hmac.new(secret.encode(), normalize_iban(iban).encode(), hashlib.sha256).hexdigest()
