"""Tweestapsverificatie met TOTP (RFC 6238: SHA-1, 30 seconden, 6 cijfers), zonder extra
afhankelijkheden. Het geheim wordt versleuteld bewaard (AES-GCM, sleutel afgeleid van
``FINANCEOS_SECRET_KEY``); herstelcodes enkel als SHA-256-hash.
"""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings

STEP_SECONDS = 30
DIGITS = 6
WINDOW = 1  # één stap ervoor of erna (klokverschil)
ISSUER = "FinanceOS"
RECOVERY_CODES = 10


class TotpKeyMissingError(RuntimeError):
    pass


def new_secret() -> str:
    """Base32-geheim van 160 bits (zoals authenticator-apps verwachten)."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _key() -> bytes:
    secret = get_settings().financeos_secret_key.get_secret_value()
    if not secret:
        raise TotpKeyMissingError("FINANCEOS_SECRET_KEY ontbreekt.")
    return hashlib.sha256(b"financeos-totp-v1:" + secret.encode()).digest()


def encrypt_secret(secret: str) -> str:
    nonce = secrets.token_bytes(12)
    data = AESGCM(_key()).encrypt(nonce, secret.encode(), b"totp")
    return base64.urlsafe_b64encode(nonce + data).decode()


def decrypt_secret(stored: str) -> str:
    raw = base64.urlsafe_b64decode(stored.encode())
    return AESGCM(_key()).decrypt(raw[:12], raw[12:], b"totp").decode()


def _code(secret: str, step: int) -> str:
    padded = secret + "=" * (-len(secret) % 8)
    key = base64.b32decode(padded, casefold=True)
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10**DIGITS).zfill(DIGITS)


def current_step(now: float | None = None) -> int:
    return int((time.time() if now is None else now) // STEP_SECONDS)


def code_at(secret: str, now: float | None = None) -> str:
    return _code(secret, current_step(now))


def verify(secret: str, code: str, last_step: int | None, now: float | None = None) -> int | None:
    """Gebruikte tijdstap als de code klopt en nog niet gebruikt is, anders None."""
    code = "".join(code.split())
    if len(code) != DIGITS or not code.isdigit():
        return None
    step = current_step(now)
    for candidate in range(step - WINDOW, step + WINDOW + 1):
        if last_step is not None and candidate <= last_step:
            continue  # elke code maar één keer
        if hmac.compare_digest(_code(secret, candidate), code):
            return candidate
    return None


def provisioning_uri(secret: str, account: str) -> str:
    label = quote(f"{ISSUER}:{account}")
    query = urlencode(
        {"secret": secret, "issuer": ISSUER, "digits": DIGITS, "period": STEP_SECONDS}
    )
    return f"otpauth://totp/{label}?{query}"


def new_recovery_codes() -> list[str]:
    """Leesbare codes (xxxx-xxxx), enkel nu getoond."""
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    return [
        "".join(secrets.choice(alphabet) for _ in range(4))
        + "-"
        + "".join(secrets.choice(alphabet) for _ in range(4))
        for _ in range(RECOVERY_CODES)
    ]


def hash_recovery_code(code: str) -> str:
    normalized = "".join(code.lower().split()).replace("-", "")
    return hashlib.sha256(b"financeos-recovery:" + normalized.encode()).hexdigest()
