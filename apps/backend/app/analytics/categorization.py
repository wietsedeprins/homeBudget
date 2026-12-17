"""Automatische categorisatie op basis van regels.

Volgorde per verrichting:
1. Handmatig gekozen categorie (``category_source='manual'``): nooit overschreven.
2. Overschrijving naar/van een eigen rekening: ``Interne overschrijving`` (telt niet als
   inkomen of uitgave).
3. Eerste passende actieve regel (hoogste ``priority``, bij gelijkheid de oudste).
4. Anders: geen categorie.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Account, CategorizationRule, Category, Transaction

INTERNAL_TRANSFER_CATEGORY = "Interne overschrijving"


@dataclass(frozen=True)
class CategorizationResult:
    checked: int
    changed: int


def _field_value(tx: Transaction, field: str) -> str | None:
    if field == "description":
        return tx.description
    if field == "counterparty":
        return tx.counterparty
    if field == "free_message":
        return tx.free_message
    if field == "counterparty_iban":
        return tx.counterparty_iban_hmac
    raise ValueError(f"onbekend veld: {field}")


def rule_matches(rule: CategorizationRule, tx: Transaction) -> bool:
    if rule.amount_sign == "credit" and tx.amount < 0:
        return False
    if rule.amount_sign == "debit" and tx.amount >= 0:
        return False
    value = _field_value(tx, rule.field)
    if not value:
        return False
    if rule.field == "counterparty_iban":
        return value == rule.pattern
    haystack, needle = value.casefold(), rule.pattern.casefold()
    if rule.match_type == "equals":
        return haystack.strip() == needle.strip()
    if rule.match_type == "starts_with":
        return haystack.startswith(needle)
    if rule.match_type == "word":
        return re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", haystack) is not None
    return needle in haystack


def first_matching_rule(
    rules: Iterable[CategorizationRule], tx: Transaction
) -> CategorizationRule | None:
    return next((r for r in rules if rule_matches(r, tx)), None)


def active_rules(session: Session) -> list[CategorizationRule]:
    return list(
        session.scalars(
            select(CategorizationRule)
            .where(CategorizationRule.is_active.is_(True))
            .order_by(CategorizationRule.priority.desc(), CategorizationRule.id)
        )
    )


def categorize(
    session: Session, transaction_ids: Sequence[int] | None = None
) -> CategorizationResult:
    """(Her)categoriseer alle niet-handmatige verrichtingen (of enkel ``transaction_ids``).

    Deterministisch: dezelfde regels en gegevens geven altijd hetzelfde resultaat. De aanroeper
    commit.
    """
    rules = active_rules(session)
    own_accounts = set(session.scalars(select(Account.iban_hmac)))
    internal_id = session.scalar(
        select(Category.id).where(Category.name == INTERNAL_TRANSFER_CATEGORY)
    )

    query = select(Transaction).where(
        (Transaction.category_source.is_(None)) | (Transaction.category_source != "manual")
    )
    if transaction_ids is not None:
        query = query.where(Transaction.id.in_(transaction_ids))

    checked = changed = 0
    for tx in session.scalars(query):
        checked += 1
        if internal_id is not None and tx.counterparty_iban_hmac in own_accounts:
            new = (internal_id, "internal", None)
        elif rule := first_matching_rule(rules, tx):
            new = (rule.category_id, "rule", rule.id)
        else:
            new = (None, None, None)
        if (tx.category_id, tx.category_source, tx.rule_id) != new:
            tx.category_id, tx.category_source, tx.rule_id = new
            changed += 1
    session.flush()
    return CategorizationResult(checked=checked, changed=changed)
