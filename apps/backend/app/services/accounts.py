"""Rekeningoverzicht met laatst bekend (geïmporteerd) saldo."""

from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Account, BankConnection, Transaction
from app.schemas.banking import AccountOut


def last_known_balance(session: Session, account_id: int) -> tuple[Decimal | None, date | None]:
    """Saldo na de laatste verrichting met saldo-informatie.

    Op de laatste dag kunnen meerdere verrichtingen staan; de laatste is die waarvan het saldo
    niet het vertrekpunt is van een andere verrichting van die dag.
    """
    last_date = session.scalar(
        select(func.max(Transaction.booking_date)).where(
            Transaction.account_id == account_id, Transaction.balance_after.is_not(None)
        )
    )
    if last_date is None:
        return None, None
    same_day = session.execute(
        select(Transaction.amount, Transaction.balance_after)
        .where(
            Transaction.account_id == account_id,
            Transaction.booking_date == last_date,
            Transaction.balance_after.is_not(None),
        )
        .order_by(Transaction.id)
    ).all()
    starting_points = {bal - amt for amt, bal in same_day}
    final = [bal for _amt, bal in same_day if bal not in starting_points]
    # Bij twijfel (geen unieke eindstand) de eerst ingelezen rij: KBC exporteert nieuwste eerst.
    return (final[0] if len(final) == 1 else same_day[0][1]), last_date


def list_accounts(session: Session, include_hidden: bool = True) -> list[AccountOut]:
    counts = dict(
        session.execute(
            select(Transaction.account_id, func.count()).group_by(Transaction.account_id)
        ).all()
    )
    stmt = (
        select(Account, BankConnection.provider)
        .join(BankConnection, Account.bank_connection_id == BankConnection.id)
        .order_by(Account.id)
    )
    if not include_hidden:
        stmt = stmt.where(Account.is_hidden.is_(False))
    rows = session.execute(stmt).all()
    result = []
    for account, provider in rows:
        balance, balance_date = last_known_balance(session, account.id)
        result.append(
            AccountOut(
                id=account.id,
                name=account.name,
                iban_masked=account.iban_masked,
                currency=account.currency,
                kind=account.kind,
                is_hidden=account.is_hidden,
                low_balance_threshold=account.low_balance_threshold,
                owner_member_id=account.owner_member_id,
                visibility=account.visibility,
                provider=provider,
                transaction_count=counts.get(account.id, 0),
                last_balance=balance,
                last_balance_date=balance_date,
            )
        )
    return result
