"""Read-only endpoints voor de MCP-server (Claude).

- Enkel GET, enkel met een API-token (``Authorization: Bearer fos_…``), nooit met een sessie.
- Dataminimalisatie: geen (gemaskeerde) IBAN's van tegenpartijen, geen vrije mededelingen,
  lange cijferreeksen in omschrijvingen gemaskeerd, maximaal 100 verrichtingen per vraag.
- Elk antwoord vermeldt de periode en de datum van de laatste import.
- Alle totalen worden hier (SQL/Python) berekend; het taalmodel neemt ze enkel over.
"""

import logging
import re
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.analytics.budgets import BudgetStatus, budget_status
from app.analytics.forecast import HORIZONS, cashflow_forecast
from app.analytics.household import (
    GroupSummary,
    household_categories,
    household_overview,
    joint_split,
)
from app.analytics.insights import monthly_insights
from app.analytics.opportunities import savings_opportunities
from app.analytics.savings import SavingsProgress, all_progress
from app.analytics.scope import ALL_VISIBLE
from app.analytics.summaries import ZERO, add_months, monthly_summary, parse_month
from app.api.deps import require_mcp_token
from app.api.finance import _resolve_month, data_freshness, get_monthly_summary
from app.core.formatting import month_name
from app.db.session import get_session
from app.models import ApiToken, Category, RecurringTransaction, Transaction
from app.schemas.finance import MonthStr
from app.schemas.mcp import (
    AccountBalance,
    BalancesOut,
    BudgetItem,
    BudgetsOutMcp,
    CashflowAccountItem,
    CashflowBalancePoint,
    CashflowEventItem,
    CashflowForecastOut,
    CategoryAmount,
    CategorySpending,
    CurrencyTotal,
    DataQuality,
    HouseholdCategoryItem,
    HouseholdGroupItem,
    HouseholdShareItem,
    HouseholdSummaryOut,
    HouseholdTopCategory,
    InsightItem,
    InsightsOut,
    Meta,
    MonthlyReportOut,
    MonthlySummaryMcp,
    RecurringItem,
    RecurringOutMcp,
    SavingsEvidence,
    SavingsItem,
    SavingsOpportunitiesOut,
    SavingsOpportunityItem,
    SavingsOutMcp,
    SpendingOut,
    TransactionItem,
    TransactionsOut,
)
from app.services.accounts import list_accounts

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/mcp", tags=["mcp"])
SessionDep = Annotated[Session, Depends(get_session)]
TokenDep = Annotated[ApiToken, Depends(require_mcp_token)]
MonthQuery = Annotated[MonthStr | None, Query(description="Maand als JJJJ-MM")]

MAX_TRANSACTIONS = 100
CENT = Decimal("0.01")
MONTHLY_FACTOR = {
    "weekly": Decimal(52) / Decimal(12),
    "monthly": Decimal(1),
    "quarterly": Decimal(1) / Decimal(3),
    "yearly": Decimal(1) / Decimal(12),
}
_LONG_NUMBER = re.compile(r"\d{6,}")


def _log(token: ApiToken, tool: str) -> None:
    logger.info("MCP-verzoek %s (token %s)", tool, token.name)


def _meta(session: Session, start: date | None = None, end: date | None = None) -> Meta:
    fresh = data_freshness(session)
    return Meta(
        period_start=start,
        period_end=end,
        first_transaction_date=fresh.first_transaction_date,
        last_transaction_date=fresh.last_transaction_date,
        last_import_at=fresh.last_import_at,
        generated_at=datetime.now(UTC),
    )


def _month_end(month: date) -> date:
    return add_months(month, 1) - timedelta(days=1)


def minimize_description(text: str, limit: int = 80) -> str:
    """Lange cijferreeksen (kaart-, referentie-, rekeningnummers) maskeren en inkorten."""
    masked = _LONG_NUMBER.sub("…", text).strip()
    return masked if len(masked) <= limit else masked[: limit - 1].rstrip() + "…"


def _category_names(session: Session) -> dict[int, str]:
    return dict(session.execute(select(Category.id, Category.name)).all())


def _q2(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


# --- Saldi ----------------------------------------------------------------------------------
@router.get("/balances", response_model=BalancesOut)
def balances(session: SessionDep, token: TokenDep) -> BalancesOut:
    _log(token, "balances")
    accounts = list_accounts(session, include_hidden=False)
    totals: dict[str, list[Decimal]] = {}
    missing: dict[str, int] = {}
    for a in accounts:
        if a.last_balance is None:
            missing[a.currency] = missing.get(a.currency, 0) + 1
        else:
            totals.setdefault(a.currency, []).append(a.last_balance)
    currencies = sorted(totals.keys() | missing.keys())
    return BalancesOut(
        meta=_meta(session),
        accounts=[
            AccountBalance(
                name=a.name,
                iban_masked=a.iban_masked,
                currency=a.currency,
                last_balance=a.last_balance,
                last_balance_date=a.last_balance_date,
                transaction_count=a.transaction_count,
            )
            for a in accounts
        ],
        totals=[
            CurrencyTotal(
                currency=c,
                total=sum(totals.get(c, []), ZERO),
                accounts_included=len(totals.get(c, [])),
                accounts_without_balance=missing.get(c, 0),
            )
            for c in currencies
        ],
    )


# --- Verrichtingen --------------------------------------------------------------------------
@router.get("/transactions", response_model=TransactionsOut)
def transactions(
    session: SessionDep,
    token: TokenDep,
    date_from: date | None = None,
    date_to: date | None = None,
    category: Annotated[str | None, Query(max_length=60)] = None,
    q: Annotated[str | None, Query(min_length=2, max_length=60)] = None,
    direction: Literal["in", "out"] | None = None,
    order: Literal["date", "amount"] = "date",
    limit: Annotated[int, Query(ge=1, le=MAX_TRANSACTIONS)] = 25,
) -> TransactionsOut:
    _log(token, "transactions")
    fresh = data_freshness(session)
    end = date_to or fresh.last_transaction_date or date.today()
    start = date_from or end - timedelta(days=30)
    if start > end:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "date_from ligt na date_to")
    filters = [
        Transaction.booking_date >= start,
        Transaction.booking_date <= end,
        ALL_VISIBLE.clause(),
    ]
    if category:
        if category.casefold() in ("zonder categorie", "geen", "none"):
            filters.append(Transaction.category_id.is_(None))
        else:
            cat_id = session.scalar(
                select(Category.id).where(func.lower(Category.name) == category.casefold())
            )
            if cat_id is None:
                names = ", ".join(sorted(_category_names(session).values()))
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                    f"Onbekende categorie. Beschikbaar: {names}, Zonder categorie",
                )
            filters.append(Transaction.category_id == cat_id)
    if direction:
        filters.append(Transaction.amount > 0 if direction == "in" else Transaction.amount < 0)
    if q:
        pattern = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        filters.append(
            or_(
                Transaction.description.ilike(pattern, escape="\\"),
                Transaction.counterparty.ilike(pattern, escape="\\"),
            )
        )

    count, income, expense = session.execute(
        select(
            func.count(),
            func.coalesce(func.sum(case((Transaction.amount > 0, Transaction.amount))), ZERO),
            func.coalesce(func.sum(case((Transaction.amount < 0, Transaction.amount))), ZERO),
        ).where(*filters)
    ).one()
    ordering = (
        (func.abs(Transaction.amount).desc(), Transaction.booking_date.desc())
        if order == "amount"
        else (Transaction.booking_date.desc(), Transaction.id.desc())
    )
    rows = session.scalars(select(Transaction).where(*filters).order_by(*ordering).limit(limit))
    names = _category_names(session)
    items = [
        TransactionItem(
            date=t.booking_date,
            amount=t.amount,
            currency=t.currency,
            counterparty=t.counterparty,
            description=minimize_description(t.description),
            category=names.get(t.category_id) if t.category_id else None,
            recurring=t.is_recurring,
        )
        for t in rows
    ]
    return TransactionsOut(
        meta=_meta(session, start, end),
        total_matching=count,
        returned=len(items),
        income_total=income,
        expense_total=-expense,
        items=items,
    )


# --- Maandoverzicht -------------------------------------------------------------------------
def _summary(session: Session, month: str | None) -> MonthlySummaryMcp:
    out = get_monthly_summary(session, ALL_VISIBLE, month)
    month_date = out.month
    last = out.data.last_transaction_date
    return MonthlySummaryMcp(
        meta=_meta(session, month_date, _month_end(month_date)),
        month=month_date.strftime("%Y-%m"),
        currency=out.currency,
        partial_month=bool(last and last < _month_end(month_date) and last >= month_date),
        income=out.income,
        expenses=out.expenses,
        net=out.net,
        transfers=out.transfers,
        previous_month=out.previous_month.strftime("%Y-%m"),
        previous_income=out.previous_income,
        previous_expenses=out.previous_expenses,
        previous_net=out.previous_income - out.previous_expenses,
        transaction_count=out.transaction_count,
        uncategorized_count=out.uncategorized_count,
        categories=[
            CategoryAmount(
                category=c.name,
                kind=c.kind,  # type: ignore[arg-type]
                total=c.total,
                previous_total=c.previous_total,
                change=c.change,
                count=c.count,
            )
            for c in out.categories
        ],
    )


@router.get("/summary/monthly", response_model=MonthlySummaryMcp)
def summary(session: SessionDep, token: TokenDep, month: MonthQuery = None) -> MonthlySummaryMcp:
    _log(token, "summary")
    return _summary(session, month)


# --- Uitgaven per categorie -----------------------------------------------------------------
@router.get("/spending/categories", response_model=SpendingOut)
def spending_by_category(
    session: SessionDep,
    token: TokenDep,
    month: MonthQuery = None,
    months: Annotated[int, Query(ge=1, le=12)] = 1,
) -> SpendingOut:
    """Uitgaven per categorie over ``months`` maanden t.e.m. ``month``."""
    _log(token, "spending")
    end_month = _resolve_month(month, session)
    start_month = add_months(end_month, -(months - 1))
    totals: dict[str, tuple[Decimal, int]] = {}
    for i in range(months):
        s = monthly_summary(session, add_months(start_month, i))
        for c in s.categories:
            if c.kind != "expense":
                continue
            total, count = totals.get(c.name, (ZERO, 0))
            totals[c.name] = (total - c.total, count + c.count)
    spent = {k: v for k, v in totals.items() if v[0] > 0}
    grand = sum((v[0] for v in spent.values()), ZERO)
    rows = sorted(spent.items(), key=lambda kv: kv[1][0], reverse=True)
    return SpendingOut(
        meta=_meta(session, start_month, _month_end(end_month)),
        months=months,
        currency="EUR",
        total_expenses=grand,
        categories=[
            CategorySpending(
                category=name,
                total=total,
                share_percent=(total * 100 / grand).quantize(Decimal("0.1"), ROUND_HALF_UP),
                monthly_average=_q2(total / months),
                count=count,
            )
            for name, (total, count) in rows
        ],
    )


# --- Terugkerende betalingen ----------------------------------------------------------------
def _recurring_items(session: Session) -> list[RecurringItem]:
    names = _category_names(session)
    rows = session.scalars(
        select(RecurringTransaction)
        .where(
            RecurringTransaction.status != "ignored",
            ALL_VISIBLE.clause(RecurringTransaction.account_id),
        )
        .order_by(RecurringTransaction.next_expected_date)
    )
    return [
        RecurringItem(
            name=r.name,
            direction="out" if r.last_amount < 0 else "in",
            frequency=r.frequency,  # type: ignore[arg-type]
            category=names.get(r.category_id) if r.category_id else None,
            last_amount=r.last_amount,
            average_amount=r.average_amount,
            previous_amount=r.previous_amount,
            price_changed=r.price_changed,
            monthly_equivalent=_q2(r.last_amount * MONTHLY_FACTOR[r.frequency]),
            currency=r.currency,
            occurrences=r.occurrences,
            last_date=r.last_date,
            next_expected_date=r.next_expected_date,
            status=r.status,  # type: ignore[arg-type]
        )
        for r in rows
    ]


INTERNAL_CATEGORIES = ("Interne overschrijving", "Sparen & beleggen")


@router.get("/recurring", response_model=RecurringOutMcp)
def recurring(session: SessionDep, token: TokenDep) -> RecurringOutMcp:
    _log(token, "recurring")
    items = _recurring_items(session)
    external = [i for i in items if i.category not in INTERNAL_CATEGORIES]
    return RecurringOutMcp(
        meta=_meta(session),
        monthly_outgoing_estimate=-sum(
            (i.monthly_equivalent for i in external if i.direction == "out"), ZERO
        ),
        monthly_incoming_estimate=sum(
            (i.monthly_equivalent for i in external if i.direction == "in"), ZERO
        ),
        items=items,
    )


# --- Budgetten ------------------------------------------------------------------------------
def _budget_item(b: BudgetStatus) -> BudgetItem:
    return BudgetItem(
        category=b.category_name,
        amount=b.amount,
        spent=b.spent,
        remaining=b.remaining,
        percent_used=b.percent_used,
        status=b.status,  # type: ignore[arg-type]
        currency=b.currency,
    )


@router.get("/budgets", response_model=BudgetsOutMcp)
def budgets(session: SessionDep, token: TokenDep, month: MonthQuery = None) -> BudgetsOutMcp:
    _log(token, "budgets")
    m = _resolve_month(month, session)
    return BudgetsOutMcp(
        meta=_meta(session, m, _month_end(m)),
        month=m.strftime("%Y-%m"),
        budgets=[_budget_item(b) for b in budget_status(session, m)],
    )


# --- Spaardoelen ----------------------------------------------------------------------------
def _savings_item(p: SavingsProgress) -> SavingsItem:
    return SavingsItem(
        name=p.goal.name,
        target_amount=p.goal.target_amount,
        current_amount=p.current_amount,
        remaining=p.remaining,
        percent=p.percent,
        source=p.source,  # type: ignore[arg-type]
        as_of=p.as_of,
        target_date=p.goal.target_date,
        months_left=p.months_left,
        required_per_month=p.required_per_month,
        currency=p.goal.currency,
    )


@router.get("/savings", response_model=SavingsOutMcp)
def savings(session: SessionDep, token: TokenDep) -> SavingsOutMcp:
    _log(token, "savings")
    return SavingsOutMcp(
        meta=_meta(session), goals=[_savings_item(p) for p in all_progress(session, date.today())]
    )


# --- Inzichten en rapport -------------------------------------------------------------------
def _insight_items(session: Session, month: date) -> list[InsightItem]:
    return [InsightItem(**vars(i)) for i in monthly_insights(session, month)]


@router.get("/insights", response_model=InsightsOut)
def insights(session: SessionDep, token: TokenDep, month: MonthQuery = None) -> InsightsOut:
    _log(token, "insights")
    m = _resolve_month(month, session)
    return InsightsOut(
        meta=_meta(session, m, _month_end(m)),
        month=m.strftime("%Y-%m"),
        insights=_insight_items(session, m),
    )


SAVINGS_INSTRUCTIONS = (
    "Bespreek deze besparingskansen in het Nederlands. Neem bedragen en de onderbouwing "
    "letterlijk over; reken niets zelf uit en verzin geen extra besparingen of bedragen. "
    "Vermeld de periode, de datum van de laatste import en de zekerheid (confidence) per kans. "
    "Het totaal is indicatief. Stel geen betalingen, overschrijvingen of beleggingen voor."
)


@router.get("/savings-opportunities", response_model=SavingsOpportunitiesOut)
def savings_opportunities_mcp(session: SessionDep, token: TokenDep) -> SavingsOpportunitiesOut:
    """Besparingskansen over alle zichtbare rekeningen, zonder de door de gebruiker verborgen."""
    _log(token, "savings_opportunities")
    report = savings_opportunities(session)
    return SavingsOpportunitiesOut(
        meta=_meta(session, report.period_start, report.period_end),
        total_yearly=report.total_yearly,
        currency=report.currency,
        hidden_by_user=report.dismissed_count,
        opportunities=[
            SavingsOpportunityItem(
                kind=o.kind,
                title=o.title,
                explanation=o.explanation,
                confidence=o.confidence,  # type: ignore[arg-type]
                monthly_saving=o.monthly_saving,
                yearly_saving=o.yearly_saving,
                currency=o.currency,
                evidence=[SavingsEvidence(**vars(e)) for e in o.evidence],
            )
            for o in report.opportunities
            if not o.dismissed
        ],
        method=report.method,
        instructions=SAVINGS_INSTRUCTIONS,
    )


CASHFLOW_INSTRUCTIONS = (
    "Bespreek deze cashflowvoorspelling in het Nederlands. Het is een prognose op basis van "
    "het laatst geïmporteerde saldo, herkende terugkerende bedragen en het gemiddelde van de "
    "variabele uitgaven, geen zekerheid en geen live saldo. Neem bedragen en datums letterlijk "
    "over; reken niets zelf uit. Vermeld het vertrekpunt (start_date) en de datum van de "
    "laatste import. Is is_stale waar, zeg dan dat de gegevens verouderd zijn. Stel geen "
    "betalingen, overschrijvingen, leningen of beleggingen voor."
)
MAX_UPCOMING = 30


@router.get("/cashflow-forecast", response_model=CashflowForecastOut)
def cashflow_forecast_mcp(
    session: SessionDep,
    token: TokenDep,
    days: Annotated[int, Query(description="Horizon: 30, 60 of 90 dagen")] = 90,
) -> CashflowForecastOut:
    """Verwacht saldo van alle zichtbare rekeningen; per rekening enkel naam of laatste cijfers."""
    _log(token, "cashflow_forecast")
    if days not in HORIZONS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Kies 30, 60 of 90 dagen.")
    report = cashflow_forecast(session, ALL_VISIBLE, days)
    weekly = report.points[::7]
    if report.points and weekly[-1] != report.points[-1]:
        weekly.append(report.points[-1])
    return CashflowForecastOut(
        meta=_meta(session, report.start_date, report.end_date),
        horizon_days=report.horizon_days,
        currency=report.currency,
        start_date=report.start_date,
        end_date=report.end_date,
        start_balance=report.start_balance,
        expected_income=report.expected_income,
        expected_fixed=report.expected_fixed,
        expected_variable=report.expected_variable,
        end_balance=report.end_balance,
        lowest_balance=report.lowest_balance,
        lowest_date=report.lowest_date,
        is_stale=report.is_stale,
        weekly_balances=[CashflowBalancePoint(date=p.date, balance=p.balance) for p in weekly],
        accounts=[
            CashflowAccountItem(
                account=a.label,
                kind=a.kind,
                start_date=a.start_date,
                start_balance=a.start_balance,
                expected_income=a.expected_income,
                expected_fixed=a.expected_fixed,
                expected_variable=a.expected_variable,
                end_balance=a.end_balance,
                lowest_balance=a.lowest_balance,
                lowest_date=a.lowest_date,
                threshold=a.threshold,
                below_threshold_from=a.below_threshold_date,
            )
            for a in report.accounts
        ],
        upcoming=[
            CashflowEventItem(date=e.date, account=e.account_label, name=e.name, amount=e.amount)
            for e in report.events[:MAX_UPCOMING]
        ],
        upcoming_total=len(report.events),
        skipped_accounts=[f"{s.label}: {s.reason}" for s in report.skipped],
        method=report.method,
        instructions=CASHFLOW_INSTRUCTIONS,
    )


HOUSEHOLD_INSTRUCTIONS = (
    "Bespreek deze gezinsanalyse in het Nederlands. Neem bedragen letterlijk over; tel niets "
    "op en reken niets uit. Groepen zijn gezinsleden (hun eigen rekeningen), 'Gezamenlijk' en "
    "'Niet toegewezen'. Bij de verdeling betekent een positief verschil dat dat gezinslid meer "
    "bijdroeg dan zijn aandeel. Vermeld de periode en de datum van de laatste import; het gaat "
    "om geïmporteerde gegevens. Wees neutraal: geen verwijten of oordelen over gezinsleden, en "
    "stel geen betalingen of overschrijvingen voor."
)
HOUSEHOLD_CATEGORIES = 15


def _household_group(g: GroupSummary) -> HouseholdGroupItem:
    return HouseholdGroupItem(
        group=g.label,
        account_count=g.account_count,
        income=g.income,
        expenses=g.expenses,
        net=g.net,
        top_categories=[
            HouseholdTopCategory(category=c.name, amount=c.amount) for c in g.top_categories
        ],
    )


@router.get("/household", response_model=HouseholdSummaryOut)
def household_summary(
    session: SessionDep,
    token: TokenDep,
    month: MonthQuery = None,
    months: Annotated[int, Query(ge=1, le=24, description="Aantal maanden")] = 12,
) -> HouseholdSummaryOut:
    """Gezinsanalyse: per persoon, verdeling gezamenlijke kosten en kosten per categorie."""
    _log(token, "household")
    m = parse_month(month) if month else None
    overview = household_overview(session, m)
    split = joint_split(session, m, months)
    cats = household_categories(session, m, months)
    start = cats.months[0] if cats.months else None
    end = _month_end(cats.months[-1]) if cats.months else None
    return HouseholdSummaryOut(
        meta=_meta(session, start, end),
        month=overview.month,
        currency=overview.currency,
        member_count=overview.member_count,
        groups=[_household_group(g) for g in overview.groups],
        total=_household_group(overview.total) if overview.total else None,
        split_mode=split.mode_label,
        split_months=len(split.months),
        joint_expenses=split.joint_expenses,
        split_totals=[
            HouseholdShareItem(
                member=s.name,
                share_percent=s.share_percent,
                contributed=s.contributed,
                expected=s.expected,
                difference=s.difference,
            )
            for s in split.totals
        ],
        categories_months=len(cats.months),
        categories=[
            HouseholdCategoryItem(category=c.name, total=c.total, monthly_average=c.average)
            for c in cats.categories[:HOUSEHOLD_CATEGORIES]
        ],
        notes=split.notes,
        method=overview.method,
        instructions=HOUSEHOLD_INSTRUCTIONS,
    )


REPORT_INSTRUCTIONS = (
    "Schrijf een kort maandrapport in het Nederlands op basis van uitsluitend deze cijfers. "
    "Neem bedragen letterlijk over; tel niets op en reken niets uit. Vermeld de periode en "
    "de datum van de laatste import, en dat het om geïmporteerde gegevens gaat (geen live "
    "saldo). Is partial_month waar, zeg dan dat de maand nog niet volledig is. Geef geen "
    "beleggingsadvies en stel geen betalingen of overschrijvingen voor."
)


@router.get("/report/monthly", response_model=MonthlyReportOut)
def monthly_report(
    session: SessionDep, token: TokenDep, month: MonthQuery = None
) -> MonthlyReportOut:
    _log(token, "report")
    return build_monthly_report(session, _resolve_month(month, session))


def build_monthly_report(session: Session, m: date) -> MonthlyReportOut:
    """Maandrapport (gedeeld door de MCP-tool en de bewaarde rapporten van Sprint 5)."""
    summ = _summary(session, m.strftime("%Y-%m"))
    top = sorted(
        (c for c in summ.categories if c.kind == "expense" and c.total < 0),
        key=lambda c: c.total,
    )[:5]
    next_month = add_months(m, 1)
    changes = [
        r for r in _recurring_items(session) if r.price_changed and m <= r.last_date < next_month
    ]
    accounts = list_accounts(session, include_hidden=False)
    return MonthlyReportOut(
        meta=summ.meta,
        month=summ.month,
        title=f"Maandrapport {month_name(m)}",
        summary=summ,
        top_expense_categories=top,
        budgets=[_budget_item(b) for b in budget_status(session, m)],
        recurring_changes=changes,
        savings=[_savings_item(p) for p in all_progress(session, date.today())],
        insights=_insight_items(session, m),
        data_quality=DataQuality(
            partial_month=summ.partial_month,
            uncategorized_count=summ.uncategorized_count,
            accounts_without_balance=sum(1 for a in accounts if a.last_balance is None),
            last_import_at=summ.meta.last_import_at,
        ),
        instructions=REPORT_INSTRUCTIONS,
    )
