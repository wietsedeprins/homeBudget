"""Besparingskansen met transparante onderbouwing (Sprint 6).

Alle bedragen worden hier in Python/SQL berekend uit de geïmporteerde verrichtingen; de
webinterface en Claude tonen ze enkel. Elke kans vermeldt hoe ze berekend is, met de cijfers
erbij (``evidence``), zodat je ze zelf kan nagaan.

Soorten kansen:
- ``duplicate_subscription``: dezelfde terugkerende betaling vanaf meerdere rekeningen.
  Besparing: de jaarkost van alle betalingen behalve de duurste.
- ``subscription_overlap``: meerdere abonnementen in dezelfde categorie (Abonnementen,
  Telecom & internet). Besparing: de jaarkost van het goedkoopste.
- ``price_increase``: een abonnement met een vaste prijs (de twee betalingen ervoor waren
  gelijk) werd het voorbije halfjaar duurder. Besparing: de meerkost per jaar.
- ``category_above_baseline``: een uitgavencategorie ligt de laatste 3 volledige maanden
  duidelijk boven je eigen gemiddelde van de maanden daarvoor. Besparing: het verschil per
  maand x 12 (terug naar je eigen niveau).
- ``bank_costs``: bankkosten van de afgelopen 12 maanden; zonder bedrag, want de besparing
  hangt af van de bankformule.

Het totaal telt enkel kansen met een bedrag die niet verborgen zijn. Een abonnement dat al in
een opzegsuggestie zit, krijgt geen aparte prijsstijging; tussen een categorietrend en een
abonnement in die categorie kan wel overlap bestaan (vermeld in de methode).
"""

import hashlib
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.recurring import FREQUENCIES
from app.analytics.scope import ALL_VISIBLE, AccountScope
from app.analytics.summaries import ZERO, add_months, first_of_month
from app.core.formatting import money, month_name
from app.models import Account, Category, InsightDismissal, RecurringTransaction, Transaction

CENT = Decimal("0.01")
CURRENCY = "EUR"
YEARLY_FACTOR = {"weekly": 52, "monthly": 12, "quarterly": 4, "yearly": 1}
FREQUENCY_LABELS = {
    "weekly": "wekelijks",
    "monthly": "maandelijks",
    "quarterly": "per kwartaal",
    "yearly": "jaarlijks",
}
FREQUENCY_ADJECTIVES = {
    "weekly": "wekelijkse",
    "monthly": "maandelijkse",
    "quarterly": "driemaandelijkse",
    "yearly": "jaarlijkse",
}
OVERLAP_CATEGORIES = ("Abonnementen", "Telecom & internet")
# Vaste lasten waar "minder uitgeven" geen realistische besparing is.
NON_DISCRETIONARY = ("Wonen", "Belastingen")
BANK_COSTS_CATEGORY = "Bankkosten"

ANALYSIS_MONTHS = 12
RECENT_MONTHS = 3
MIN_BASELINE_MONTHS = 3
CATEGORY_MIN_DIFF = Decimal("15.00")  # per maand
CATEGORY_MIN_RATIO = Decimal("0.15")
PRICE_INCREASE_DAYS = 183
BANK_COSTS_MIN = Decimal("30.00")  # over de analyseperiode
NOTIFY_MIN_YEARLY = Decimal("50.00")

METHOD = [
    "Periode: de laatste 12 volledige maanden met gegevens; een maand die nog niet volledig "
    "geïmporteerd is, telt niet mee.",
    "Abonnementen: herkende terugkerende uitgaven die nog actief zijn. Jaarkost = laatste "
    "bedrag x aantal betalingen per jaar (wekelijks 52, maandelijks 12, per kwartaal 4).",
    "Prijsstijging: enkel bij een vaste prijs (de twee betalingen ervoor waren gelijk), zodat "
    "wisselende bedragen zoals boodschappen niet meetellen.",
    "Categorietrend: gemiddelde van de laatste 3 maanden tegenover het gemiddelde van de "
    "maanden daarvoor (minstens 3). Gemeld vanaf € 15 en 15 % meer per maand. Wonen en "
    "Belastingen tellen niet mee.",
    "Interne overschrijvingen en sparen tellen nooit als uitgave.",
    "Het totaal is indicatief: een categorietrend kan deels hetzelfde abonnement bevatten.",
]


@dataclass(frozen=True)
class Evidence:
    label: str
    amount: Decimal | None = None
    text: str | None = None


@dataclass(frozen=True)
class Opportunity:
    key: str
    kind: str
    title: str
    explanation: str
    confidence: str  # high | medium | low
    monthly_saving: Decimal | None
    yearly_saving: Decimal | None
    currency: str
    evidence: list[Evidence] = field(default_factory=list)
    link: str = "/besparen"
    dismissed: bool = False


@dataclass(frozen=True)
class OpportunityReport:
    scope_label: str
    period_start: date | None
    period_end: date | None
    last_transaction_date: date | None
    currency: str
    total_yearly: Decimal
    opportunities: list[Opportunity]
    dismissed_count: int
    method: list[str]


def _q(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _short_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def last_complete_month(latest: date) -> date:
    """Laatste volledig geïmporteerde maand: die van ``latest`` als dat de laatste dag is."""
    if (latest + timedelta(days=1)).month != latest.month:
        return first_of_month(latest)
    return add_months(first_of_month(latest), -1)


def _account_labels(session: Session) -> dict[int, str]:
    rows = session.execute(select(Account.id, Account.name, Account.iban_masked)).all()
    return {i: (name or masked) for i, name, masked in rows}


# --- Abonnementen ------------------------------------------------------------------------------
@dataclass(frozen=True)
class _Sub:
    record: RecurringTransaction
    category: str | None
    yearly: Decimal  # positief

    @property
    def label(self) -> str:
        return f"{self.record.name} ({FREQUENCY_LABELS[self.record.frequency]})"


def _active_subscriptions(session: Session, scope: AccountScope) -> list[_Sub]:
    latest_per_account = dict(
        session.execute(
            select(Transaction.account_id, func.max(Transaction.booking_date))
            .where(scope.clause())
            .group_by(Transaction.account_id)
        ).all()
    )
    rows = session.execute(
        select(RecurringTransaction, Category.name, Category.kind)
        .outerjoin(Category, RecurringTransaction.category_id == Category.id)
        .where(
            RecurringTransaction.status != "ignored",
            RecurringTransaction.last_amount < 0,
            RecurringTransaction.currency == CURRENCY,
            scope.clause(RecurringTransaction.account_id),
        )
        .order_by(RecurringTransaction.id)
    ).all()
    subs = []
    for record, cat_name, cat_kind in rows:
        if cat_kind == "transfer":
            continue
        latest = latest_per_account.get(record.account_id)
        nominal = FREQUENCIES[record.frequency][2]
        if latest is None or record.last_date < latest - timedelta(days=2 * nominal):
            continue  # niet meer actief
        yearly = _q(-record.last_amount * YEARLY_FACTOR[record.frequency])
        subs.append(_Sub(record, cat_name, yearly))
    return subs


def _duplicates(subs: list[_Sub], labels: dict[int, str]) -> tuple[list[Opportunity], set[int]]:
    by_merchant: dict[str, list[_Sub]] = defaultdict(list)
    for s in subs:
        by_merchant[s.record.merchant_key].append(s)
    found, covered = [], set()
    for merchant, group in by_merchant.items():
        if len({s.record.account_id for s in group}) < 2:
            continue
        group = sorted(group, key=lambda s: s.yearly, reverse=True)
        saving = sum((s.yearly for s in group[1:]), ZERO)
        covered.update(s.record.id for s in group[1:])
        name = group[0].record.name
        found.append(
            Opportunity(
                key=f"duplicate:{_short_hash(merchant)}",
                kind="duplicate_subscription",
                title=f"{name} wordt van {len(group)} rekeningen betaald",
                explanation=(
                    f"Dezelfde terugkerende betaling aan {name} komt van meerdere rekeningen. "
                    f"Is één ervan overbodig, dan bespaar je tot {money(saving)} per jaar "
                    "(de jaarkost van alle betalingen behalve de duurste)."
                ),
                confidence="medium",
                monthly_saving=_q(saving / 12),
                yearly_saving=saving,
                currency=CURRENCY,
                evidence=[
                    Evidence(
                        label=f"{s.label} – {labels.get(s.record.account_id, 'Rekening')}",
                        amount=s.yearly,
                        text="per jaar",
                    )
                    for s in group
                ],
                link="/abonnementen",
            )
        )
    return found, covered


def _overlaps(subs: list[_Sub], covered: set[int]) -> tuple[list[Opportunity], set[int]]:
    found, newly_covered = [], set()
    by_category: dict[str, dict[str, _Sub]] = defaultdict(dict)
    for s in subs:
        if s.category in OVERLAP_CATEGORIES and s.record.id not in covered:
            # Eén per handelaar (de duurste), zodat dubbele rekeningen niet meetellen.
            current = by_category[s.category].get(s.record.merchant_key)
            if current is None or s.yearly > current.yearly:
                by_category[s.category][s.record.merchant_key] = s
    for category, merchants in sorted(by_category.items()):
        if len(merchants) < 2:
            continue
        group = sorted(merchants.values(), key=lambda s: s.yearly, reverse=True)
        cheapest = group[-1]
        newly_covered.add(cheapest.record.id)
        total = sum((s.yearly for s in group), ZERO)
        ids = ",".join(str(s.record.id) for s in sorted(group, key=lambda s: s.record.id))
        found.append(
            Opportunity(
                key=f"overlap:{_short_hash(category + ':' + ids)}",
                kind="subscription_overlap",
                title=f"{len(group)} lopende betalingen in {category}",
                explanation=(
                    f"Je betaalt samen {money(total)} per jaar aan {len(group)} "
                    f"verschillende diensten in {category}. Heb je ze allemaal nodig? Het "
                    f"goedkoopste ({cheapest.record.name}) opzeggen bespaart "
                    f"{money(cheapest.yearly)} per jaar."
                ),
                confidence="low",
                monthly_saving=_q(cheapest.yearly / 12),
                yearly_saving=cheapest.yearly,
                currency=CURRENCY,
                evidence=[Evidence(label=s.label, amount=s.yearly, text="per jaar") for s in group]
                + [Evidence(label="Samen per jaar", amount=total)],
                link="/abonnementen",
            )
        )
    return found, newly_covered


def _payment_history(session: Session, ids: list[int]) -> dict[int, list[Decimal]]:
    history: dict[int, list[Decimal]] = defaultdict(list)
    if ids:
        for rid, amount in session.execute(
            select(Transaction.recurring_id, Transaction.amount)
            .where(Transaction.recurring_id.in_(ids))
            .order_by(Transaction.booking_date, Transaction.id)
        ):
            history[rid].append(amount)
    return history


def _price_increases(
    subs: list[_Sub], covered: set[int], latest: date, history: dict[int, list[Decimal]]
) -> list[Opportunity]:
    """Enkel bij een vaste prijs: de twee betalingen vóór de laatste hadden exact hetzelfde
    bedrag. Wisselende bedragen (bv. boodschappen bij dezelfde winkel) tellen niet."""
    found = []
    for s in subs:
        r = s.record
        if r.id in covered or r.previous_amount is None:
            continue
        amounts = history.get(r.id, [])
        if len(amounts) < 3 or amounts[-2] != amounts[-3]:
            continue
        last, previous = -r.last_amount, -r.previous_amount
        if last <= previous or r.last_date < latest - timedelta(days=PRICE_INCREASE_DAYS):
            continue
        per_payment = last - previous
        yearly = _q(per_payment * YEARLY_FACTOR[r.frequency])
        found.append(
            Opportunity(
                key=f"price:{r.id}:{last}",
                kind="price_increase",
                title=f"{r.name} werd duurder",
                explanation=(
                    f"De laatste betaling ({r.last_date.strftime('%d/%m/%Y')}) was "
                    f"{money(last)}, de vorige {money(previous)}. Bij een "
                    f"{FREQUENCY_ADJECTIVES[r.frequency]} betaling is dat {money(yearly)} per "
                    "jaar meer. Vraag naar een goedkopere formule of vergelijk aanbieders."
                ),
                confidence="high",
                monthly_saving=_q(yearly / 12),
                yearly_saving=yearly,
                currency=CURRENCY,
                evidence=[
                    Evidence(label="Laatste betaling", amount=last),
                    Evidence(label="Vorige betaling", amount=previous),
                    Evidence(label="Verschil per betaling", amount=per_payment),
                    Evidence(label="Betalingen per jaar", text=str(YEARLY_FACTOR[r.frequency])),
                ],
                link="/abonnementen",
            )
        )
    return found


# --- Categorieën -------------------------------------------------------------------------------
def _category_spending(
    session: Session, scope: AccountScope, start: date, end: date
) -> tuple[dict[tuple[int, str], dict[date, Decimal]], set[date]]:
    """Netto uitgaven (positief) per uitgavencategorie en maand, plus maanden met gegevens."""
    month_col = func.date_trunc("month", Transaction.booking_date)
    base = [
        Transaction.booking_date >= start,
        Transaction.booking_date < end,
        Transaction.currency == CURRENCY,
        scope.clause(),
    ]
    rows = session.execute(
        select(Category.id, Category.name, month_col, func.sum(Transaction.amount))
        .join(Category, Transaction.category_id == Category.id)
        .where(*base, Category.kind == "expense")
        .group_by(Category.id, Category.name, month_col)
    ).all()
    spending: dict[tuple[int, str], dict[date, Decimal]] = defaultdict(dict)
    for cat_id, name, month, total in rows:
        spending[(cat_id, name)][month.date()] = -total
    months = {m.date() for (m,) in session.execute(select(month_col).where(*base).distinct())}
    return spending, months


def _category_trends(
    spending: dict[tuple[int, str], dict[date, Decimal]],
    months_with_data: set[date],
    last_month: date,
) -> list[Opportunity]:
    recent = [add_months(last_month, -i) for i in range(RECENT_MONTHS)][::-1]
    baseline = [
        m
        for m in (add_months(last_month, -i) for i in range(RECENT_MONTHS, ANALYSIS_MONTHS))
        if m in months_with_data
    ]
    if any(m not in months_with_data for m in recent) or len(baseline) < MIN_BASELINE_MONTHS:
        return []
    found = []
    for (cat_id, name), per_month in sorted(spending.items(), key=lambda kv: kv[0][1]):
        if name in NON_DISCRETIONARY or name == BANK_COSTS_CATEGORY:
            continue
        recent_avg = _q(sum((per_month.get(m, ZERO) for m in recent), ZERO) / len(recent))
        base_avg = _q(sum((per_month.get(m, ZERO) for m in baseline), ZERO) / len(baseline))
        diff = recent_avg - base_avg
        if base_avg <= 0 or diff < CATEGORY_MIN_DIFF or diff / base_avg < CATEGORY_MIN_RATIO:
            continue
        yearly = diff * 12
        recent_label = f"{month_name(recent[0])} – {month_name(recent[-1])}"
        base_label = f"{len(baseline)} maanden daarvoor"
        found.append(
            Opportunity(
                key=f"category:{cat_id}:{last_month:%Y-%m}",
                kind="category_above_baseline",
                title=f"{name}: meer dan je gewoonlijk uitgeeft",
                explanation=(
                    f"De laatste {len(recent)} maanden gaf je gemiddeld {money(recent_avg)} "
                    f"per maand uit aan {name}, tegenover {money(base_avg)} in de "
                    f"{len(baseline)} maanden daarvoor. Terug naar je eigen niveau bespaart "
                    f"ongeveer {money(diff)} per maand of {money(yearly)} per jaar."
                ),
                confidence="medium",
                monthly_saving=diff,
                yearly_saving=yearly,
                currency=CURRENCY,
                evidence=[
                    *(
                        Evidence(label=month_name(m).capitalize(), amount=per_month.get(m, ZERO))
                        for m in recent
                    ),
                    Evidence(label=f"Gemiddeld per maand ({recent_label})", amount=recent_avg),
                    Evidence(label=f"Gemiddeld per maand ({base_label})", amount=base_avg),
                    Evidence(label="Verschil per maand", amount=diff),
                ],
                link="/transacties",
            )
        )
    return found


def _bank_costs(
    spending: dict[tuple[int, str], dict[date, Decimal]],
    months_with_data: set[date],
    last_month: date,
) -> list[Opportunity]:
    for (_cat_id, name), per_month in spending.items():
        if name != BANK_COSTS_CATEGORY:
            continue
        total = sum(per_month.values(), ZERO)
        if total < BANK_COSTS_MIN:
            return []
        n = len(months_with_data)
        return [
            Opportunity(
                key=f"bankcosts:{last_month:%Y-%m}",
                kind="bank_costs",
                title=f"{money(total)} bankkosten in {n} maanden",
                explanation=(
                    f"Je betaalde {money(total)} aan bankkosten in de laatste {n} maanden met "
                    "gegevens. Vergelijk je bankformule: sommige formules zijn goedkoper of "
                    "gratis. De besparing hangt af van de formule, daarom staat er geen bedrag."
                ),
                confidence="low",
                monthly_saving=None,
                yearly_saving=None,
                currency=CURRENCY,
                evidence=[
                    Evidence(label="Bankkosten in de periode", amount=total),
                    Evidence(label="Maanden met gegevens", text=str(n)),
                ],
                link="/transacties",
            )
        ]
    return []


# --- Samen -------------------------------------------------------------------------------------
def savings_opportunities(session: Session, scope: AccountScope = ALL_VISIBLE) -> OpportunityReport:
    latest = session.scalar(
        select(func.max(Transaction.booking_date)).where(
            scope.clause(), Transaction.currency == CURRENCY
        )
    )
    if latest is None:
        return OpportunityReport(scope.label, None, None, None, CURRENCY, ZERO, [], 0, METHOD)
    last_month = last_complete_month(latest)
    start = add_months(last_month, -(ANALYSIS_MONTHS - 1))
    end = add_months(last_month, 1)

    subs = _active_subscriptions(session, scope)
    labels = _account_labels(session)
    duplicates, covered = _duplicates(subs, labels)
    overlaps, more_covered = _overlaps(subs, covered)
    history = _payment_history(session, [s.record.id for s in subs])
    price = _price_increases(subs, covered | more_covered, latest, history)
    spending, months_with_data = _category_spending(session, scope, start, end)
    items = [
        *duplicates,
        *overlaps,
        *price,
        *_category_trends(spending, months_with_data, last_month),
        *_bank_costs(spending, months_with_data, last_month),
    ]

    dismissed_keys = set(session.scalars(select(InsightDismissal.key)))
    items = [replace(o, dismissed=o.key in dismissed_keys) for o in items]
    items.sort(key=lambda o: (o.dismissed, o.yearly_saving is None, -(o.yearly_saving or ZERO)))
    active = [o for o in items if not o.dismissed]
    total = sum((o.yearly_saving for o in active if o.yearly_saving is not None), ZERO)
    data_start = min(months_with_data) if months_with_data else start
    return OpportunityReport(
        scope_label=scope.label,
        period_start=max(start, data_start),
        period_end=end - timedelta(days=1),
        last_transaction_date=latest,
        currency=CURRENCY,
        total_yearly=_q(total),
        opportunities=items,
        dismissed_count=len(items) - len(active),
        method=METHOD,
    )
