"""Herkenning van terugkerende betalingen (abonnementen, vaste kosten, loon).

Een reeks verrichtingen bij dezelfde tegenpartij (zelfde rekening, zelfde richting) geldt als
terugkerend wanneer:
- ze vaak genoeg voorkomt (3x; jaarlijks 2x),
- minstens 75% van de tussenpozen bij één frequentie past (wekelijks, maandelijks, ...),
- minstens 75% van de bedragen binnen 20% van het mediaanbedrag ligt (boodschappen bij
  dezelfde supermarkt variëren te veel en vallen dus af),
- de reeks nog actief is: de laatste verrichting ligt niet meer dan twee periodes vóór de
  laatst geïmporteerde verrichting van de rekening.
"""

import re
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import RecurringTransaction, Transaction

# frequentie -> (min. dagen, max. dagen, nominale dagen, min. aantal)
MONTHS_PER_PERIOD = {"monthly": 1, "quarterly": 3, "yearly": 12}
FREQUENCIES: dict[str, tuple[int, int, int, int]] = {
    "weekly": (5, 9, 7, 3),
    "monthly": (26, 35, 30, 3),
    "quarterly": (80, 100, 91, 3),
    "yearly": (350, 380, 365, 2),
}
REGULARITY = 0.75
AMOUNT_TOLERANCE = Decimal("0.20")

_PREFIXES = re.compile(
    r"^(betaling (met )?(debetkaart|kredietkaart|bancontact|via [a-z ]+)|"
    r"europese (domiciliering|overschrijving)( (naar|van))?|domiciliering|"
    r"doorlopende opdracht|instant overschrijving( (naar|van))?)\s*"
)
_NOISE = re.compile(r"[\d/:.,\-+*#]+")


def normalize_description(description: str) -> str:
    text = description.casefold()
    text = _PREFIXES.sub("", text)
    text = _NOISE.sub(" ", text)
    words = text.split()
    return " ".join(words[:5])


def merchant_key(tx: Transaction) -> str:
    direction = "in" if tx.amount >= 0 else "out"
    if tx.counterparty_iban_hmac:
        return f"{direction}|iban:{tx.counterparty_iban_hmac}"
    if tx.counterparty and tx.counterparty.strip():
        return f"{direction}|name:{' '.join(tx.counterparty.casefold().split())}"
    return f"{direction}|desc:{normalize_description(tx.description)}"


def display_name(txs: list[Transaction]) -> str:
    names = [t.counterparty for t in txs if t.counterparty]
    if names:
        return Counter(names).most_common(1)[0][0]
    return normalize_description(txs[-1].description).title() or "Onbekend"


def next_expected(last: date, frequency: str) -> date:
    """Volgende verwachte datum; maandelijkse reeksen behouden de dag van de maand."""
    if frequency == "weekly":
        return last + timedelta(days=7)
    index = last.year * 12 + last.month - 1 + MONTHS_PER_PERIOD[frequency]
    year, month = divmod(index, 12)
    month += 1
    days_in_month = (date(year + month // 12, month % 12 + 1, 1) - timedelta(days=1)).day
    return date(year, month, min(last.day, days_in_month))


@dataclass(frozen=True)
class Detection:
    frequency: str
    nominal_days: int


def classify(dates: list[date]) -> Detection | None:
    intervals = [(b - a).days for a, b in zip(dates, dates[1:], strict=False)]
    if not intervals:
        return None
    for name, (low, high, nominal, minimum) in FREQUENCIES.items():
        if len(dates) < minimum:
            continue
        fitting = sum(low <= i <= high for i in intervals)
        if fitting / len(intervals) >= REGULARITY:
            return Detection(name, nominal)
    return None


def amounts_consistent(amounts: list[Decimal]) -> bool:
    median = Decimal(statistics.median(abs(a) for a in amounts))
    if median == 0:
        return False
    within = sum(abs(abs(a) - median) <= median * AMOUNT_TOLERANCE for a in amounts)
    return within / len(amounts) >= REGULARITY


def detect_recurring(session: Session) -> list[RecurringTransaction]:
    """Herbereken terugkerende reeksen voor alle rekeningen. De aanroeper commit.

    Bestaande reeksen behouden hun status (``confirmed``/``ignored``); reeksen die niet langer
    gedetecteerd worden en enkel ``detected`` waren, worden verwijderd.
    """
    latest_per_account = dict(
        session.execute(
            select(Transaction.account_id, func.max(Transaction.booking_date)).group_by(
                Transaction.account_id
            )
        ).all()
    )
    groups: dict[tuple[int, str], list[Transaction]] = defaultdict(list)
    for tx in session.scalars(
        select(Transaction).order_by(Transaction.booking_date, Transaction.id)
    ):
        groups[(tx.account_id, merchant_key(tx))].append(tx)

    existing = {
        (r.account_id, r.merchant_key): r for r in session.scalars(select(RecurringTransaction))
    }
    session.execute(update(Transaction).values(is_recurring=False, recurring_id=None))

    found: list[RecurringTransaction] = []
    seen: set[tuple[int, str]] = set()
    for (account_id, key), txs in groups.items():
        dates = [t.booking_date for t in txs]
        detection = classify(dates)
        if detection is None or not amounts_consistent([t.amount for t in txs]):
            continue
        last_date = dates[-1]
        if last_date < latest_per_account[account_id] - timedelta(days=2 * detection.nominal_days):
            continue  # beëindigd

        amounts = [t.amount for t in txs]
        categories = Counter(t.category_id for t in txs if t.category_id is not None)
        values = {
            "name": display_name(txs)[:200],
            "category_id": categories.most_common(1)[0][0] if categories else None,
            "frequency": detection.frequency,
            "average_amount": (sum(amounts, Decimal(0)) / len(amounts)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_EVEN
            ),
            "last_amount": amounts[-1],
            "previous_amount": amounts[-2],
            "currency": txs[-1].currency,
            "occurrences": len(txs),
            "first_date": dates[0],
            "last_date": last_date,
            "next_expected_date": next_expected(last_date, detection.frequency),
        }
        record = existing.get((account_id, key))
        if record is None:
            record = RecurringTransaction(account_id=account_id, merchant_key=key, **values)
            session.add(record)
        else:
            for field, value in values.items():
                setattr(record, field, value)
        session.flush()
        seen.add((account_id, key))
        if record.status != "ignored":
            for tx in txs:
                tx.is_recurring = True
                tx.recurring_id = record.id
            found.append(record)

    for key, record in existing.items():
        if key not in seen and record.status == "detected":
            session.delete(record)
    session.flush()
    return found
