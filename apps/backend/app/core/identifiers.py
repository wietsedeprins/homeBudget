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


_IBAN_SHAPE = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]{8,30}$")


def is_valid_iban(iban: str) -> bool:
    """Vorm + ISO 13616-controlegetal (mod 97)."""
    compact = normalize_iban(iban)
    if not _IBAN_SHAPE.match(compact):
        return False
    rearranged = compact[4:] + compact[:4]
    digits = "".join(str(int(ch, 36)) for ch in rearranged)
    return int(digits) % 97 == 1


def iban_hmac(iban: str, key: str | None = None) -> str:
    secret = key if key is not None else get_settings().financeos_secret_key.get_secret_value()
    if not secret:
        raise MissingSecretKeyError("FINANCEOS_SECRET_KEY is niet ingesteld")
    return hmac.new(secret.encode(), normalize_iban(iban).encode(), hashlib.sha256).hexdigest()
