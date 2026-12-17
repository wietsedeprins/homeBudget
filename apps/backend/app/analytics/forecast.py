"""Cashflowvoorspelling (Sprint 7): verwacht saldo per rekening voor de komende 30-90 dagen.

Alles wordt hier in Python berekend uit de geïmporteerde gegevens; de webinterface en Claude
tonen het enkel. Een voorspelling is geen zekerheid: ze vertrekt van het laatst geïmporteerde
saldo, niet van een live saldo.

Per rekening:
- **Vertrekpunt**: het laatst bekende saldo uit de import (``last_known_balance``), plus de
  verrichtingen van latere dagen zonder saldo-informatie.
- **Vaste bedragen**: elke herkende terugkerende reeks (niet genegeerd) herhaalt zich met haar
  frequentie en haar laatste bedrag (een recente prijsstijging telt dus mee). De eerste keer is
  de eerste verwachte datum na het vertrekpunt; een gemiste betaling wordt niet ingehaald.
  Overschrijvingen naar een eigen rekening tellen mee: kiest de gebruiker beide rekeningen, dan
  heffen ze elkaar op in het totaal.
- **Variabele uitgaven**: de niet-terugkerende uitgaven van de 90 dagen tot het vertrekpunt
  (zonder interne overschrijvingen en sparen), als gemiddelde per dag doorgetrokken. Eenmalige
  inkomsten tellen bewust niet mee (voorzichtige schatting).

Eindsaldo = vertrekpunt + verwachte inkomsten + verwachte vaste uitgaven - variabele uitgaven.
Een waarschuwing volgt wanneer het verwachte saldo onder de drempel van de rekening zakt
(standaard € 0).
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.recurring import MONTHS_PER_PERIOD
from app.analytics.scope import ALL_VISIBLE, AccountScope
from app.models import Account, Category, RecurringTransaction, Transaction
from app.services.accounts import last_known_balance

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
CURRENCY = "EUR"
HORIZONS = (30, 60, 90)
DEFAULT_HORIZON = 90
VARIABLE_WINDOW_DAYS = 90
MIN_VARIABLE_DAYS = 28  # minder geschiedenis: geen schatting van variabele uitgaven
STALE_DAYS = 35
DEFAULT_THRESHOLD = ZERO

METHOD = [
    "Vertrekpunt: het laatst geïmporteerde saldo van elke rekening (geen live saldo); "
    "latere verrichtingen zonder saldo worden erbij geteld.",
    "Vaste bedragen: herkende terugkerende inkomsten en uitgaven (loon, huur, abonnementen, "
    "...) herhalen zich met hun frequentie en hun laatste bedrag. Een gemiste betaling wordt "
    "niet ingehaald; genegeerde reeksen tellen niet mee.",
    "Variabele uitgaven: het gemiddelde per dag van je niet-terugkerende uitgaven in de 90 "
    "dagen voor het vertrekpunt (bv. boodschappen, restaurant), zonder interne "
    "overschrijvingen en sparen. Met minder dan 28 dagen gegevens wordt dit niet geschat.",
    "Eenmalige inkomsten (terugbetalingen, premies) tellen niet mee: de voorspelling is "
    "eerder voorzichtig.",
    "Overschrijvingen tussen je eigen rekeningen heffen elkaar op als je beide rekeningen kiest.",
    "Waarschuwing: wanneer het verwachte saldo onder de drempel van de rekening zakt "
    "(instelbaar bij Rekeningen, standaard € 0).",
]


def _q(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def occurrence(last: date, frequency: str, k: int) -> date:
    """De k-de volgende datum na ``last``; maandreeksen behouden de dag (31 → 30/28 → 31)."""
    if frequency == "weekly":
        return last + timedelta(days=7 * k)
    index = last.year * 12 + last.month - 1 + MONTHS_PER_PERIOD[frequency] * k
    year, month0 = divmod(index, 12)
    month = month0 + 1
    next_first = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return date(year, month, min(last.day, (next_first - timedelta(days=1)).day))


@dataclass(frozen=True)
class ForecastEvent:
    date: date
    account_id: int
    account_label: str
    name: str
    amount: Decimal
    currency: str
    frequency: str


@dataclass(frozen=True)
class ForecastPoint:
    date: date
    balance: Decimal


@dataclass(frozen=True)
class AccountForecast:
    account_id: int
    label: str
    kind: str
    currency: str
    start_date: date
    start_balance: Decimal
    expected_income: Decimal
    expected_fixed: Decimal  # negatief
    expected_variable: Decimal  # negatief
    variable_per_month: Decimal  # negatief, per 30 dagen
    end_balance: Decimal
    lowest_balance: Decimal
    lowest_date: date
    threshold: Decimal
    threshold_is_default: bool
    below_threshold_date: date | None


@dataclass(frozen=True)
class SkippedAccount:
    label: str
    reason: str


@dataclass(frozen=True)
class ForecastWarning:
    account_id: int
    account_label: str
    date: date
    balance: Decimal
    threshold: Decimal
    currency: str


@dataclass(frozen=True)
class ForecastReport:
    scope_label: str
    currency: str
    horizon_days: int
    start_date: date | None
    end_date: date | None
    start_balance: Decimal
    end_balance: Decimal
    lowest_balance: Decimal
    lowest_date: date | None
    expected_income: Decimal
    expected_fixed: Decimal
    expected_variable: Decimal
    is_stale: bool
    points: list[ForecastPoint]
    accounts: list[AccountForecast]
    events: list[ForecastEvent]
    warnings: list[ForecastWarning]
    skipped: list[SkippedAccount] = field(default_factory=list)
    method: list[str] = field(default_factory=lambda: list(METHOD))


def account_label(account: Account) -> str:
    """Naam, anders enkel de laatste 4 cijfers (ook in meldingen en voor Claude)."""
    return account.name or f"rekening …{account.iban_masked[-4:]}"


def _variable_daily(session: Session, account_id: int, start: date) -> Decimal:
    """Gemiddelde niet-terugkerende uitgave per dag (negatief), ongerond."""
    first = session.scalar(
        select(func.min(Transaction.booking_date)).where(Transaction.account_id == account_id)
    )
    if first is None:
        return Decimal(0)
    window_start = max(first, start - timedelta(days=VARIABLE_WINDOW_DAYS - 1))
    days = (start - window_start).days + 1
    if days < MIN_VARIABLE_DAYS:
        return Decimal(0)
    total = session.scalar(
        select(func.coalesce(func.sum(Transaction.amount), 0))
        .outerjoin(Category, Transaction.category_id == Category.id)
        .where(
            Transaction.account_id == account_id,
            Transaction.booking_date >= window_start,
            Transaction.booking_date <= start,
            Transaction.amount < 0,
            Transaction.recurring_id.is_(None),
            func.coalesce(Category.kind, "expense") != "transfer",
        )
    )
    return Decimal(total) / Decimal(days)


def _roll_forward(
    session: Session, account_id: int, balance: Decimal, balance_date: date
) -> tuple[Decimal, date]:
    """Verrichtingen na het laatste saldo (zonder saldo-informatie) tellen exact mee."""
    total, last = session.execute(
        select(func.sum(Transaction.amount), func.max(Transaction.booking_date)).where(
            Transaction.account_id == account_id, Transaction.booking_date > balance_date
        )
    ).one()
    if last is None:
        return balance, balance_date
    return balance + total, last


def _events(
    session: Session, account: Account, start: date, end: date, label: str
) -> list[ForecastEvent]:
    events: list[ForecastEvent] = []
    for r in session.scalars(
        select(RecurringTransaction)
        .where(
            RecurringTransaction.account_id == account.id,
            RecurringTransaction.status != "ignored",
        )
        .order_by(RecurringTransaction.id)
    ):
        k = 1
        while (d := occurrence(r.last_date, r.frequency, k)) <= end:
            if d > start:
                events.append(
                    ForecastEvent(
                        date=d,
                        account_id=account.id,
                        account_label=label,
                        name=r.name,
                        amount=r.last_amount,
                        currency=r.currency,
                        frequency=r.frequency,
                    )
                )
            k += 1
    return events


def cashflow_forecast(
    session: Session,
    scope: AccountScope = ALL_VISIBLE,
    horizon_days: int = DEFAULT_HORIZON,
    today: date | None = None,
) -> ForecastReport:
    today = today or date.today()
    accounts = list(
        session.scalars(select(Account).where(scope.clause(Account.id)).order_by(Account.id))
    )
    starts: dict[int, tuple[Decimal, date]] = {}
    skipped: list[SkippedAccount] = []
    for a in accounts:
        if a.currency != CURRENCY:
            skipped.append(SkippedAccount(account_label(a), f"Andere munt ({a.currency})."))
            continue
        balance, balance_date = last_known_balance(session, a.id)
        if balance is None or balance_date is None:
            skipped.append(
                SkippedAccount(account_label(a), "Geen saldo in de geïmporteerde gegevens.")
            )
            continue
        starts[a.id] = _roll_forward(session, a.id, balance, balance_date)

    if not starts:
        return ForecastReport(
            scope_label=scope.label,
            currency=CURRENCY,
            horizon_days=horizon_days,
            start_date=None,
            end_date=None,
            start_balance=ZERO,
            end_balance=ZERO,
            lowest_balance=ZERO,
            lowest_date=None,
            expected_income=ZERO,
            expected_fixed=ZERO,
            expected_variable=ZERO,
            is_stale=False,
            points=[],
            accounts=[],
            events=[],
            warnings=[],
            skipped=skipped,
        )

    reference = max(d for _b, d in starts.values())
    end = reference + timedelta(days=horizon_days)
    totals: dict[date, Decimal] = defaultdict(lambda: ZERO)
    results: list[AccountForecast] = []
    all_events: list[ForecastEvent] = []
    warnings: list[ForecastWarning] = []

    for a in accounts:
        if a.id not in starts:
            continue
        start_balance, start = starts[a.id]
        label = account_label(a)
        events = _events(session, a, start, end, label)
        all_events.extend(events)
        per_day: dict[date, Decimal] = defaultdict(lambda: ZERO)
        for e in events:
            per_day[e.date] += e.amount
        daily_variable = _variable_daily(session, a.id, start)
        threshold = (
            a.low_balance_threshold if a.low_balance_threshold is not None else DEFAULT_THRESHOLD
        )

        fixed_running = ZERO
        lowest, lowest_date = start_balance, start
        below = start if start_balance < threshold else None
        balance = start_balance
        for n in range((end - start).days + 1):
            d = start + timedelta(days=n)
            fixed_running += per_day.get(d, ZERO)
            balance = start_balance + fixed_running + _q(daily_variable * n)
            if balance < lowest:
                lowest, lowest_date = balance, d
            if below is None and balance < threshold:
                below = d
            if d >= reference:
                totals[d] += balance

        income = sum((e.amount for e in events if e.amount > 0), ZERO)
        fixed = sum((e.amount for e in events if e.amount < 0), ZERO)
        variable = _q(daily_variable * (end - start).days)
        results.append(
            AccountForecast(
                account_id=a.id,
                label=label,
                kind=a.kind,
                currency=a.currency,
                start_date=start,
                start_balance=start_balance,
                expected_income=income,
                expected_fixed=fixed,
                expected_variable=variable,
                variable_per_month=_q(daily_variable * 30),
                end_balance=balance,
                lowest_balance=lowest,
                lowest_date=lowest_date,
                threshold=threshold,
                threshold_is_default=a.low_balance_threshold is None,
                below_threshold_date=below,
            )
        )
        if below is not None:
            warnings.append(
                ForecastWarning(
                    account_id=a.id,
                    account_label=label,
                    date=below,
                    balance=lowest,
                    threshold=threshold,
                    currency=a.currency,
                )
            )

    points = [ForecastPoint(d, totals[d]) for d in sorted(totals)]
    low_point = min(points, key=lambda p: (p.balance, p.date))
    all_events.sort(key=lambda e: (e.date, e.account_id, e.name))
    warnings.sort(key=lambda w: w.date)
    return ForecastReport(
        scope_label=scope.label,
        currency=CURRENCY,
        horizon_days=horizon_days,
        start_date=reference,
        end_date=end,
        start_balance=sum((r.start_balance for r in results), ZERO),
        end_balance=points[-1].balance,
        lowest_balance=low_point.balance,
        lowest_date=low_point.date,
        expected_income=sum((r.expected_income for r in results), ZERO),
        expected_fixed=sum((r.expected_fixed for r in results), ZERO),
        expected_variable=sum((r.expected_variable for r in results), ZERO),
        is_stale=reference < today - timedelta(days=STALE_DAYS),
        points=points,
        accounts=results,
        events=all_events,
        warnings=warnings,
        skipped=skipped,
    )
