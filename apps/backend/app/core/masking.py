"""Maskering van gevoelige gegevens voor logs en weergave.

Volledige rekeningnummers mogen nooit in logs terechtkomen (zie docs/SECURITY.md).
"""

import re

_IBAN_RE = re.compile(r"\b([A-Z]{2})(\d{2})((?:\s?[A-Z0-9]){8,30})\b")


def mask_iban(iban: str) -> str:
    """Toon enkel landcode en laatste vier tekens.

    ``BE68539007547034`` -> ``BE** **** **** 7034``
    """
    compact = re.sub(r"\s+", "", iban or "").upper()
    if len(compact) < 8:
        return "****"
    return f"{compact[:2]}** **** **** {compact[-4:]}"


def mask_ibans_in_text(text: str) -> str:
    """Vervang elk IBAN-achtig nummer in vrije tekst door de gemaskeerde vorm."""
    return _IBAN_RE.sub(lambda m: mask_iban(m.group(0)), text)
