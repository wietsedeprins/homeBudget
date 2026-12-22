"""Gezinsanalyse (Sprint 8): per persoon, gezinskosten per categorie en verdeling van de
gezamenlijke kosten.

Groepen (enkel zichtbare rekeningen, samen exact "alle rekeningen"):
- één groep per gezinslid: rekeningen met ``owner_member_id`` = dat gezinslid;
- "Gezamenlijk": rekeningen van de soort ``joint`` (ongeacht een eigenaar);
- "Niet toegewezen": de overige rekeningen.

Bedragen komen uit ``monthly_summary`` (dezelfde regels als het overzicht: interne
overschrijvingen en sparen tellen niet als inkomen of uitgave).

Verdeling gezamenlijke kosten per maand:
- kosten = uitgaven van de gezamenlijke rekening(en) die maand;
- bijdrage van een gezinslid = stortingen op de gezamenlijke rekening(en) vanaf een rekening
  van dat gezinslid (eigen rekeningen in FinanceOS of extra opgegeven rekeningnummers);
- verwacht = kosten x aandeel; verschil = bijdrage - verwacht (positief = meer bijgedragen).
Aandeel: gelijk (``equal``), afgesproken percentages (``fixed``, samen 100 %) of naar inkomen
van die maand (``income``). Kan dat niet (bv. inkomen onbekend), dan gelijk, met een notitie.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.scope import ALL_VISIBLE, AccountScope
from app.analytics.summaries import ZERO, add_months, first_of_month, latest_month, monthly_summary
from app.core.formatting import month_name
from app.models import (
    Account,
    HouseholdMember,
    HouseholdMemberIban,
    HouseholdSettings,
    Transaction,
)

CENT = Decimal("0.01")
HUNDRED = Decimal(100)
CURRENCY = "EUR"
TOP_CATEGORIES = 5
SPLIT_LABELS = {
    "equal": "Gelijk verdeeld",
    "fixed": "Afgesproken percentages",
    "income": "Naar inkomen",
}

METHOD = [
    "Per persoon: inkomsten en uitgaven van de rekeningen die bij een gezinslid horen "
    "(instelbaar bij Rekeningen). Gezamenlijke rekeningen vormen een aparte groep.",
    "Interne overschrijvingen tussen je eigen rekeningen en sparen tellen niet als inkomen of "
    "uitgave; verborgen rekeningen tellen niet mee.",
    "Gezamenlijke kosten: de uitgaven van de gezamenlijke rekening(en) in die maand.",
    "Bijdrage: stortingen op de gezamenlijke rekening vanaf een rekening van dat gezinslid "
    "(een geïmporteerde rekening of een rekeningnummer dat je bij het gezinslid opgaf).",
    "Verwacht aandeel: de kosten x het aandeel (gelijk, afgesproken percentages of naar het "
    "inkomen van die maand). Verschil = bijdrage - verwacht aandeel.",
]


def _q(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class HouseholdGroup:
    key: str  # member:<id> | joint | unassigned
    label: str
    member_id: int | None
    account_ids: tuple[int, ...]

    @property
    def scope(self) -> AccountScope:
        return AccountScope(self.account_ids, self.label)


def household_groups(session: Session) -> list[HouseholdGroup]:
    members = list(session.scalars(select(HouseholdMember).order_by(HouseholdMember.id)))
    accounts = list(
        session.scalars(select(Account).where(Account.is_hidden.is_(False)).order_by(Account.id))
    )
    by_member: dict[int, list[int]] = defaultdict(list)
    joint: list[int] = []
    unassigned: list[int] = []
    for a in accounts:
        if a.kind == "joint":
            joint.append(a.id)
        elif a.owner_member_id is not None:
            by_member[a.owner_member_id].append(a.id)
        else:
            unassigned.append(a.id)
    groups = [
        HouseholdGroup(f"member:{m.id}", m.name, m.id, tuple(by_member[m.id])) for m in members
    ]
    if joint:
        groups.append(HouseholdGroup("joint", "Gezamenlijk", None, tuple(joint)))
    if unassigned:
        groups.append(HouseholdGroup("unassigned", "Niet toegewezen", None, tuple(unassigned)))
    return groups


def _period_end(session: Session, month: date | None) -> date | None:
    return first_of_month(month) if month else latest_month(session)


# --- Per persoon ----------------------------------------------------------------------------
@dataclass(frozen=True)
class CategoryAmount:
    name: str
    amount: Decimal  # positief


@dataclass(frozen=True)
class GroupSummary:
    key: str
    label: str
    member_id: int | None
    account_count: int
    income: Decimal
    expenses: Decimal
    net: Decimal
    top_categories: list[CategoryAmount]


@dataclass(frozen=True)
class HouseholdOverview:
    month: date | None
    currency: str
    groups: list[GroupSummary]
    total: GroupSummary | None
    member_count: int
    method: list[str] = field(default_factory=lambda: list(METHOD))


def _group_summary(
    session: Session, month: date, key: str, label: str, member_id: int | None, scope: AccountScope
) -> GroupSummary:
    s = monthly_summary(session, month, CURRENCY, scope)
    expenses = sorted(
        (c for c in s.categories if c.kind == "expense" and c.total < 0), key=lambda c: c.total
    )
    return GroupSummary(
        key=key,
        label=label,
        member_id=member_id,
        account_count=len(scope.account_ids) if scope.account_ids is not None else 0,
        income=s.income,
        expenses=s.expenses,
        net=s.net,
        top_categories=[CategoryAmount(c.name, -c.total) for c in expenses[:TOP_CATEGORIES]],
    )


def household_overview(session: Session, month: date | None = None) -> HouseholdOverview:
    groups = household_groups(session)
    member_count = sum(g.member_id is not None for g in groups)
    end = _period_end(session, month)
    if end is None:
        return HouseholdOverview(None, CURRENCY, [], None, member_count)
    summaries = [_group_summary(session, end, g.key, g.label, g.member_id, g.scope) for g in groups]
    total = _group_summary(session, end, "total", "Gezin samen", None, ALL_VISIBLE)
    visible = session.scalar(
        select(func.count()).select_from(Account).where(Account.is_hidden.is_(False))
    )
    total = GroupSummary(**{**vars(total), "account_count": visible or 0})
    return HouseholdOverview(end, CURRENCY, summaries, total, member_count)


# --- Gezinskosten per categorie ------------------------------------------------------------
@dataclass(frozen=True)
class CategoryTrend:
    name: str
    monthly: list[Decimal]  # positief, per maand (oud → nieuw)
    total: Decimal
    average: Decimal
    by_group: dict[str, Decimal]  # groepssleutel → totaal over de periode


@dataclass(frozen=True)
class HouseholdCategories:
    months: list[date]
    currency: str
    groups: list[tuple[str, str]]  # (sleutel, label)
    categories: list[CategoryTrend]
    monthly_totals: list[Decimal]
    total: Decimal


def _expenses_by_category(session: Session, month: date, scope: AccountScope) -> dict[str, Decimal]:
    s = monthly_summary(session, month, CURRENCY, scope)
    return {c.name: -c.total for c in s.categories if c.kind == "expense" and c.total < 0}


def household_categories(
    session: Session, end_month: date | None = None, months: int = 12
) -> HouseholdCategories:
    end = _period_end(session, end_month)
    groups = household_groups(session)
    if end is None:
        return HouseholdCategories([], CURRENCY, [], [], [], ZERO)
    first = session.scalar(select(func.min(Transaction.booking_date)))
    start = max(add_months(end, -(months - 1)), first_of_month(first)) if first else end
    period: list[date] = []
    m = start
    while m <= end:
        period.append(m)
        m = add_months(m, 1)

    per_month = [_expenses_by_category(session, m, ALL_VISIBLE) for m in period]
    per_group: dict[str, dict[str, Decimal]] = {}
    for g in groups:
        totals: dict[str, Decimal] = defaultdict(lambda: ZERO)
        for m in period:
            for name, amount in _expenses_by_category(session, m, g.scope).items():
                totals[name] += amount
        per_group[g.key] = totals

    names = {name for month_values in per_month for name in month_values}
    trends = []
    for name in names:
        monthly = [values.get(name, ZERO) for values in per_month]
        total = sum(monthly, ZERO)
        trends.append(
            CategoryTrend(
                name=name,
                monthly=monthly,
                total=total,
                average=_q(total / len(period)),
                by_group={g.key: per_group[g.key].get(name, ZERO) for g in groups},
            )
        )
    trends.sort(key=lambda t: (-t.total, t.name))
    monthly_totals = [sum(values.values(), ZERO) for values in per_month]
    return HouseholdCategories(
        months=period,
        currency=CURRENCY,
        groups=[(g.key, g.label) for g in groups],
        categories=trends,
        monthly_totals=monthly_totals,
        total=sum(monthly_totals, ZERO),
    )


# --- Verdeling gezamenlijke kosten -----------------------------------------------------------
@dataclass(frozen=True)
class MemberShare:
    member_id: int
    name: str
    share_percent: Decimal
    contributed: Decimal
    expected: Decimal
    difference: Decimal


@dataclass(frozen=True)
class SplitMonth:
    month: date
    joint_expenses: Decimal
    other_deposits: Decimal  # stortingen op de gezamenlijke rekening van niemand van het gezin
    mode_used: str
    members: list[MemberShare]


@dataclass(frozen=True)
class SplitReport:
    mode: str
    mode_label: str
    currency: str
    joint_account_count: int
    months: list[SplitMonth]
    totals: list[MemberShare]
    joint_expenses: Decimal
    notes: list[str]
    method: list[str] = field(default_factory=lambda: list(METHOD))


def _member_hmacs(session: Session) -> dict[str, int]:
    """Rekeningnummer-HMAC → gezinslid (eigen rekeningen, ook verborgen, + extra nummers)."""
    owners: dict[str, int] = {}
    for key, member_id in session.execute(
        select(Account.iban_hmac, Account.owner_member_id).where(
            Account.owner_member_id.is_not(None), Account.kind != "joint"
        )
    ):
        owners[key] = member_id
    for key, member_id in session.execute(
        select(HouseholdMemberIban.iban_hmac, HouseholdMemberIban.member_id)
    ):
        owners[key] = member_id
    return owners


def _shares(
    mode: str,
    members: list[HouseholdMember],
    incomes: dict[int, Decimal],
) -> tuple[dict[int, Decimal], str, str | None]:
    """Aandeel per gezinslid in procent (ongerond), gebruikte modus en eventuele notitie."""
    equal = {m.id: HUNDRED / len(members) for m in members}
    if mode == "fixed":
        values = [m.split_percent for m in members]
        if any(v is None for v in values) or sum(values, ZERO) != HUNDRED:  # type: ignore[arg-type]
            return equal, "equal", "De afgesproken percentages vormen samen geen 100 %."
        return {m.id: Decimal(m.split_percent) for m in members}, "fixed", None  # type: ignore[arg-type]
    if mode == "income":
        missing = [m.name for m in members if incomes.get(m.id, ZERO) <= 0]
        if missing:
            return equal, "equal", "Geen inkomen gevonden voor " + ", ".join(missing) + "."
        total = sum(incomes.values(), ZERO)
        return {m.id: incomes[m.id] * HUNDRED / total for m in members}, "income", None
    return equal, "equal", None


def joint_split(session: Session, end_month: date | None = None, months: int = 12) -> SplitReport:
    settings = session.scalar(select(HouseholdSettings))  # één rij per gezin (RLS)
    mode = settings.split_mode if settings else "equal"
    members = list(session.scalars(select(HouseholdMember).order_by(HouseholdMember.id)))
    groups = household_groups(session)
    joint = next((g for g in groups if g.key == "joint"), None)
    notes: list[str] = []
    end = _period_end(session, end_month)

    def empty(note: str) -> SplitReport:
        return SplitReport(mode, SPLIT_LABELS[mode], CURRENCY, 0, [], [], ZERO, [*notes, note])

    if not members:
        return empty("Voeg eerst gezinsleden toe.")
    if joint is None:
        return empty(
            "Geen gezamenlijke rekening: kies bij Rekeningen de soort 'Gezamenlijke rekening'."
        )
    if end is None:
        return empty("Nog geen gegevens.")

    first = session.scalar(
        select(func.min(Transaction.booking_date)).where(
            Transaction.account_id.in_(joint.account_ids)
        )
    )
    if first is None:
        return empty("De gezamenlijke rekening heeft nog geen verrichtingen.")
    start = max(add_months(end, -(months - 1)), first_of_month(first))
    owners = _member_hmacs(session)
    fallback: dict[str, list[date]] = {}
    member_groups = {g.member_id: g for g in groups if g.member_id is not None}

    result_months: list[SplitMonth] = []
    totals: dict[int, list[Decimal]] = {m.id: [ZERO, ZERO] for m in members}  # bijdrage, verwacht
    total_expenses = ZERO
    m = start
    while m <= end:
        expenses = monthly_summary(session, m, CURRENCY, joint.scope).expenses
        deposits = session.execute(
            select(Transaction.counterparty_iban_hmac, func.sum(Transaction.amount))
            .where(
                joint.scope.clause(),
                Transaction.amount > 0,
                Transaction.booking_date >= m,
                Transaction.booking_date < add_months(m, 1),
                Transaction.currency == CURRENCY,
            )
            .group_by(Transaction.counterparty_iban_hmac)
        ).all()
        contributed: dict[int, Decimal] = defaultdict(lambda: ZERO)
        other = ZERO
        for hmac_value, amount in deposits:
            owner = owners.get(hmac_value) if hmac_value else None
            if owner is None:
                other += amount
            else:
                contributed[owner] += amount

        incomes = {}
        if mode == "income":
            for member in members:
                group = member_groups.get(member.id)
                incomes[member.id] = (
                    monthly_summary(session, m, CURRENCY, group.scope).income if group else ZERO
                )
        shares, used, note = _shares(mode, members, incomes)
        if note:
            fallback.setdefault(note, []).append(m)

        expected_left = expenses
        rows: list[MemberShare] = []
        for i, member in enumerate(members):
            expected = (
                expected_left
                if i == len(members) - 1
                else _q(expenses * shares[member.id] / HUNDRED)
            )
            expected_left -= expected
            got = contributed[member.id]
            totals[member.id][0] += got
            totals[member.id][1] += expected
            rows.append(
                MemberShare(
                    member.id, member.name, _q(shares[member.id]), got, expected, got - expected
                )
            )
        total_expenses += expenses
        result_months.append(SplitMonth(m, expenses, other, used, rows))
        m = add_months(m, 1)

    for note, fallback_months in fallback.items():  # één notitie per reden, niet per maand
        if len(fallback_months) == 1:
            when = month_name(fallback_months[0]).capitalize()
        else:
            when = f"{len(fallback_months)} maanden ({month_name(fallback_months[0])} – "
            when += f"{month_name(fallback_months[-1])})"
        notes.append(f"{when}: {note} Daar gelijk verdeeld.")

    total_rows = []
    for member in members:
        got, expected = totals[member.id]
        share = _q(expected * HUNDRED / total_expenses) if total_expenses else ZERO
        total_rows.append(MemberShare(member.id, member.name, share, got, expected, got - expected))
    return SplitReport(
        mode=mode,
        mode_label=SPLIT_LABELS[mode],
        currency=CURRENCY,
        joint_account_count=len(joint.account_ids),
        months=result_months,
        totals=total_rows,
        joint_expenses=total_expenses,
        notes=notes,
    )
