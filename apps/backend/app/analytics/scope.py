"""Welke rekeningen tellen mee in een analyse (overzicht, budgetten, inzichten, besparingen).

Standaard: alle rekeningen die niet verborgen zijn. Een expliciete keuze (rekening-id's of een
soort) beperkt dat verder; expliciet gekozen rekeningen tellen ook mee als ze verborgen zijn.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import ColumnElement, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.models import Account, Transaction

KIND_LABELS = {
    "checking": "Zichtrekeningen",
    "savings": "Spaarrekeningen",
    "joint": "Gezamenlijke rekeningen",
    "other": "Andere rekeningen",
}


@dataclass(frozen=True)
class AccountScope:
    """``account_ids=None``: alle zichtbare rekeningen."""

    account_ids: tuple[int, ...] | None = None
    label: str = "Alle rekeningen"

    def clause(self, column: InstrumentedAttribute[int] | None = None) -> ColumnElement[bool]:
        column = column if column is not None else Transaction.account_id
        if self.account_ids is not None:
            return column.in_(self.account_ids)
        return column.in_(select(Account.id).where(Account.is_hidden.is_(False)))

    @property
    def is_default(self) -> bool:
        return self.account_ids is None


ALL_VISIBLE = AccountScope()


class ScopeError(ValueError):
    pass


def resolve_scope(
    session: Session, account_ids: Sequence[int] | None = None, kind: str | None = None
) -> AccountScope:
    """Rekeningkeuze uit de API omzetten naar een ``AccountScope``."""
    if account_ids:
        ids = tuple(sorted(set(account_ids)))
        found = session.execute(
            select(Account.id, Account.name, Account.iban_masked).where(Account.id.in_(ids))
        ).all()
        if len(found) != len(ids):
            raise ScopeError("Onbekende rekening.")
        if len(found) == 1:
            _, name, masked = found[0]
            label = name or masked
        else:
            label = f"{len(found)} rekeningen"
        return AccountScope(ids, label)
    if kind:
        if kind not in KIND_LABELS:
            raise ScopeError("Onbekende soort rekening.")
        ids = tuple(
            session.scalars(
                select(Account.id)
                .where(Account.kind == kind, Account.is_hidden.is_(False))
                .order_by(Account.id)
            )
        )
        return AccountScope(ids, KIND_LABELS[kind])
    return ALL_VISIBLE
