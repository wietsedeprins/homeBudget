"""Bankimports via provider-adapters."""

from app.imports.base import BankAdapter
from app.imports.kbc import KbcCsvAdapter

ADAPTERS: dict[str, BankAdapter] = {a.provider: a for a in (KbcCsvAdapter(),)}


def get_adapter(provider: str) -> BankAdapter:
    try:
        return ADAPTERS[provider]
    except KeyError as exc:
        raise ValueError(f"onbekende importbron: {provider}") from exc
