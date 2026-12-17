"""Finance Engine: categorisatie, terugkerende betalingen, samenvattingen, budgetten en
spaardoelen. Alle data is fictief."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.budgets import budget_status
from app.analytics.categorization import categorize
from app.analytics.engine import process_all
from app.analytics.recurring import classify, next_expected, normalize_description
from app.analytics.savings import goal_progress, months_between
from app.analytics.scope import AccountScope, ScopeError, resolve_scope
from app.analytics.summaries import add_months, monthly_series, monthly_summary
from app.imports.kbc import KbcCsvAdapter
from app.models import (
    Account,
    Budget,
    CategorizationRule,
    Category,
    RecurringTransaction,
    SavingsGoal,
    Transaction,
)
from app.services.importer import import_file
from tests.kbc_builder import EMPLOYER, LANDLORD, MAIN, SAVINGS, Row, build, monthly

D = Decimal


def load(session: Session, rows: list[Row], name: str = "test.csv", **kw) -> None:
    record = import_file(session, KbcCsvAdapter(), name, build(rows, **kw))
    assert record.status == "completed", record.errors


def cat_id(session: Session, name: str) -> int:
    return session.scalar(select(Category.id).where(Category.name == name))


def category_of(session: Session, description: str) -> str | None:
    tx = session.scalars(select(Transaction).where(Transaction.description == description)).one()
    if tx.category_id is None:
        return None
    return session.get(Category, tx.category_id).name


# --- Pure functies --------------------------------------------------------------------------
def test_normalize_description() -> None:
    assert normalize_description("BETALING DEBETKAART 01-12 NETFLIX.COM 1234") == "netflix com"
    assert normalize_description("EUROPESE DOMICILIERING VAN Telenet BV ref 9876") == (
        "telenet bv ref"
    )


@pytest.mark.parametrize(
    ("days", "expected"),
    [
        ([0, 7, 14, 21], "weekly"),
        ([0, 31, 59, 90, 120], "monthly"),
        ([0, 30, 61, 120], None),  # 1 afwijking op 3 tussenpozen: 66% < 75%
        ([0, 91, 182, 273], "quarterly"),
        ([0, 365], "yearly"),
        ([0, 3, 50, 51], None),
        ([0, 30], None),  # maandelijks vereist 3 keer
    ],
)
def test_classify(days: list[int], expected: str | None) -> None:
    from datetime import timedelta

    start = date(2026, 1, 1)
    result = classify([start + timedelta(days=d) for d in days])
    assert (result.frequency if result else None) == expected


@pytest.mark.parametrize(
    ("last", "frequency", "expected"),
    [
        (date(2026, 11, 15), "monthly", date(2026, 12, 15)),
        (date(2026, 1, 31), "monthly", date(2026, 2, 28)),
        (date(2026, 12, 31), "monthly", date(2027, 1, 31)),
        (date(2026, 11, 30), "quarterly", date(2027, 2, 28)),
        (date(2026, 3, 1), "yearly", date(2027, 3, 1)),
        (date(2026, 12, 29), "weekly", date(2027, 1, 5)),
    ],
)
def test_next_expected(last: date, frequency: str, expected: date) -> None:
    assert next_expected(last, frequency) == expected


def test_add_months_and_months_between() -> None:
    assert add_months(date(2026, 12, 1), 1) == date(2027, 1, 1)
    assert add_months(date(2026, 1, 1), -1) == date(2025, 12, 1)
    assert months_between(date(2026, 12, 17), date(2027, 6, 1)) == 6
    assert months_between(date(2026, 12, 17), date(2026, 1, 1)) == 0


# --- Categorisatie --------------------------------------------------------------------------


@pytest.mark.db
def test_system_rules_categorize_on_import(session: Session) -> None:
    load(
        session,
        [
            Row(date(2026, 12, 1), "-45,20", "BETALING DEBETKAART 01-12 COLRUYT GENT"),
            Row(date(2026, 12, 2), "12,00", "TERUGBETALING COLRUYT GENT"),
            Row(date(2026, 12, 3), "-60,00", "EUROPESE DOMICILIERING PROXIMUS NV"),
            Row(date(2026, 12, 4), "-9,99", "ONBEKENDE WINKEL"),
        ],
    )
    assert category_of(session, "BETALING DEBETKAART 01-12 COLRUYT GENT") == "Boodschappen"
    assert category_of(session, "TERUGBETALING COLRUYT GENT") is None  # regel enkel voor uitgaven
    assert category_of(session, "EUROPESE DOMICILIERING PROXIMUS NV") == "Telecom & internet"
    assert category_of(session, "ONBEKENDE WINKEL") is None


@pytest.mark.db
def test_user_rule_priority_and_manual_override(session: Session) -> None:
    load(session, [Row(date(2026, 12, 1), "-45,20", "COLRUYT BRICO")])
    assert category_of(session, "COLRUYT BRICO") == "Boodschappen"

    session.add(
        CategorizationRule(
            category_id=cat_id(session, "Vrije tijd"), field="description", pattern="brico"
        )
    )
    session.flush()
    process_all(session)
    assert category_of(session, "COLRUYT BRICO") == "Vrije tijd"

    tx = session.scalars(select(Transaction)).one()
    tx.category_id, tx.category_source = cat_id(session, "Diversen"), "manual"
    session.commit()
    process_all(session)
    assert category_of(session, "COLRUYT BRICO") == "Diversen"


@pytest.mark.db
def test_internal_transfers_are_recognized_after_second_account_import(session: Session) -> None:
    load(
        session,
        [Row(date(2026, 12, 5), "-500,00", "NAAR SPAARREKENING", counterparty_iban=SAVINGS)],
    )
    assert category_of(session, "NAAR SPAARREKENING") is None  # spaarrekening nog onbekend

    load(
        session,
        [
            Row(
                date(2026, 12, 5),
                "500,00",
                "VAN ZICHTREKENING",
                counterparty_iban=MAIN,
                account=SAVINGS,
            )
        ],
        name="spaar.csv",
        account_name="Spaarrekening",
    )
    assert category_of(session, "NAAR SPAARREKENING") == "Interne overschrijving"
    assert category_of(session, "VAN ZICHTREKENING") == "Interne overschrijving"


@pytest.mark.db
def test_categorize_is_idempotent(session: Session) -> None:
    load(session, [Row(date(2026, 12, 1), "-45,20", "DELHAIZE")])
    assert categorize(session).changed == 0


# --- Terugkerende betalingen ----------------------------------------------------------------
@pytest.mark.db
def test_subscription_with_price_change(session: Session) -> None:
    rows = monthly(date(2026, 6, 15), 6, "-13,99", "NETFLIX.COM", counterparty="NETFLIX")
    rows[-1].amount = "-15,99"
    load(session, rows)
    rec = session.scalars(select(RecurringTransaction)).one()
    assert rec.name == "NETFLIX"
    assert rec.frequency == "monthly"
    assert rec.occurrences == 6
    assert rec.last_amount == D("-15.99")
    assert rec.previous_amount == D("-13.99")
    assert rec.price_changed
    assert rec.next_expected_date == date(2026, 12, 15)
    assert session.get(Category, rec.category_id).name == "Abonnementen"
    assert all(t.is_recurring for t in session.scalars(select(Transaction)))


@pytest.mark.db
def test_salary_and_rent_are_recurring(session: Session) -> None:
    load(
        session,
        monthly(date(2026, 7, 25), 5, "2.500,00", "LOON", counterparty_iban=EMPLOYER)
        + monthly(date(2026, 7, 1), 6, "-850,00", "HUUR", counterparty_iban=LANDLORD),
    )
    names = {r.name: r for r in session.scalars(select(RecurringTransaction))}
    assert len(names) == 2
    amounts = sorted(r.average_amount for r in names.values())
    assert amounts == [D("-850.00"), D("2500.00")]


@pytest.mark.db
def test_groceries_with_varying_amounts_are_not_recurring(session: Session) -> None:
    amounts = ["-23,10", "-87,40", "-45,00", "-130,25", "-12,99", "-66,60"]
    rows = [
        Row(date(2026, 11, 1 + 7 * i % 28 + i), a, "COLRUYT", counterparty="COLRUYT")
        for i, a in enumerate(amounts)
    ]
    load(session, rows)
    assert session.scalars(select(RecurringTransaction)).all() == []


@pytest.mark.db
def test_cancelled_subscription_is_not_active(session: Session) -> None:
    rows = monthly(date(2026, 1, 10), 4, "-9,99", "SPOTIFY", counterparty="SPOTIFY")
    rows.append(Row(date(2026, 12, 1), "-5,00", "BAKKER"))
    load(session, rows)
    assert session.scalars(select(RecurringTransaction)).all() == []


@pytest.mark.db
def test_ignored_status_survives_redetection(session: Session) -> None:
    load(session, monthly(date(2026, 8, 3), 5, "-4,99", "ICLOUD", counterparty="APPLE"))
    rec = session.scalars(select(RecurringTransaction)).one()
    rec.status = "ignored"
    session.commit()
    process_all(session)
    rec = session.scalars(select(RecurringTransaction)).one()
    assert rec.status == "ignored"
    assert not any(t.is_recurring for t in session.scalars(select(Transaction)))


# --- Samenvattingen -------------------------------------------------------------------------
@pytest.fixture
def december(session: Session) -> Session:
    load(
        session,
        [
            Row(date(2026, 11, 25), "2.400,00", "LOON NOVEMBER", counterparty_iban=EMPLOYER),
            Row(date(2026, 11, 26), "-80,00", "COLRUYT"),
            Row(date(2026, 12, 1), "-850,00", "HUUR", counterparty_iban=LANDLORD),
            Row(date(2026, 12, 3), "-100,00", "DELHAIZE"),
            Row(date(2026, 12, 4), "-0,10", "PARKING"),
            Row(date(2026, 12, 4), "-0,20", "PARKING"),
            Row(date(2026, 12, 10), "-500,00", "NAAR SPAREN", counterparty_iban=SAVINGS),
            Row(date(2026, 12, 24), "2.500,00", "LOON DECEMBER", counterparty_iban=EMPLOYER),
            Row(date(2026, 12, 28), "25,00", "TERUGBETALING DELHAIZE"),
        ],
    )
    load(
        session,
        [Row(date(2026, 12, 10), "500,00", "VAN ZICHT", counterparty_iban=MAIN, account=SAVINGS)],
        name="spaar.csv",
        account_name="Spaarrekening",
    )
    # Terugbetaling handmatig bij Boodschappen: verlaagt de uitgaven i.p.v. inkomen te zijn.
    refund = session.scalars(
        select(Transaction).where(Transaction.description == "TERUGBETALING DELHAIZE")
    ).one()
    refund.category_id, refund.category_source = cat_id(session, "Boodschappen"), "manual"
    session.commit()
    return session


@pytest.mark.db
def test_monthly_summary_is_exact(december: Session) -> None:
    s = monthly_summary(december, date(2026, 12, 1))
    # Inkomen: loon (zonder categorie, positief) 2500
    assert s.income == D("2500.00")
    # Uitgaven: huur 850 + Delhaize 100 - terugbetaling 25 + parking 0,10 + 0,20
    assert s.expenses == D("925.30")
    assert s.net == D("1574.70")
    # Interne overschrijving telt niet mee (beide kanten heffen elkaar op)
    assert s.transfers == D("0.00")
    assert s.transaction_count == 8
    by_name = {c.name: c.total for c in s.categories}
    assert by_name["Boodschappen"] == D("-75.00")
    assert by_name["Interne overschrijving"] == D("0.00")
    assert isinstance(s.income, Decimal)


@pytest.mark.db
def test_monthly_summary_per_account(december: Session) -> None:
    savings_id = december.scalar(
        select(Transaction.account_id).where(Transaction.description == "VAN ZICHT")
    )
    s = monthly_summary(december, date(2026, 12, 1), scope=AccountScope((savings_id,)))
    assert (s.income, s.expenses, s.transfers) == (D("0.00"), D("0.00"), D("500.00"))


@pytest.mark.db
def test_scope_hidden_and_kind(december: Session) -> None:
    main_id, savings_id = (
        december.scalar(select(Transaction.account_id).where(Transaction.description == d))
        for d in ("HUUR", "VAN ZICHT")
    )
    main = december.get(Account, main_id)
    savings = december.get(Account, savings_id)
    savings.kind = "savings"
    december.commit()

    by_kind = resolve_scope(december, kind="savings")
    assert by_kind.account_ids == (savings_id,) and by_kind.label == "Spaarrekeningen"
    s = monthly_summary(december, date(2026, 12, 1), scope=by_kind)
    assert s.transaction_count == 1

    # Verborgen rekening telt niet mee in de standaardkeuze, wel als ze expliciet gekozen wordt.
    main.is_hidden = True
    december.commit()
    assert monthly_summary(december, date(2026, 12, 1)).transaction_count == 1
    explicit = resolve_scope(december, account_ids=[main_id])
    assert monthly_summary(december, date(2026, 12, 1), scope=explicit).expenses == D("925.30")
    assert resolve_scope(december, kind="checking").account_ids == ()
    with pytest.raises(ScopeError):
        resolve_scope(december, account_ids=[999999])
    with pytest.raises(ScopeError):
        resolve_scope(december, kind="crypto")


@pytest.mark.db
def test_monthly_series_includes_empty_months(december: Session) -> None:
    series = monthly_series(december, date(2026, 12, 1), months=3)
    assert [m.month for m in series] == [date(2026, 10, 1), date(2026, 11, 1), date(2026, 12, 1)]
    assert series[0].income == D("0.00")
    assert (series[1].income, series[1].expenses) == (D("2400.00"), D("80.00"))
    assert series[2].net == D("1574.70")


# --- Budgetten ------------------------------------------------------------------------------
@pytest.mark.db
def test_budget_status(december: Session) -> None:
    groceries = cat_id(december, "Boodschappen")
    housing = cat_id(december, "Wonen")
    december.add_all(
        [
            Budget(category_id=groceries, amount=D("200.00"), start_month=date(2026, 1, 1)),
            # Nieuwer budget vervangt het oude vanaf december
            Budget(category_id=groceries, amount=D("90.00"), start_month=date(2026, 12, 1)),
            Budget(category_id=housing, amount=D("500.00"), start_month=date(2026, 1, 1)),
        ]
    )
    december.commit()
    status = {s.category_name: s for s in budget_status(december, date(2026, 12, 1))}
    g = status["Boodschappen"]
    assert (g.amount, g.spent, g.remaining) == (D("90.00"), D("75.00"), D("15.00"))
    assert g.percent_used == D("83.3")
    assert g.status == "warning"
    # Huur is niet gecategoriseerd als Wonen -> niets uitgegeven in die categorie
    assert status["Wonen"].status == "ok"

    november = {s.category_name: s for s in budget_status(december, date(2026, 11, 1))}
    assert november["Boodschappen"].amount == D("200.00")
    assert november["Boodschappen"].spent == D("80.00")


@pytest.mark.db
def test_budget_over(december: Session) -> None:
    december.add(
        Budget(
            category_id=cat_id(december, "Boodschappen"),
            amount=D("50.00"),
            start_month=date(2026, 12, 1),
        )
    )
    december.commit()
    (s,) = budget_status(december, date(2026, 12, 1))
    assert s.status == "over"
    assert s.remaining == D("-25.00")


# --- Spaardoelen ----------------------------------------------------------------------------
@pytest.mark.db
def test_savings_goal_linked_to_account(session: Session) -> None:
    load(
        session,
        [Row(date(2026, 12, 1), "1.000,00", "STORTING", account=SAVINGS, balance="3000,00")],
        account_name="Spaarrekening",
    )
    account_id = session.scalar(select(Transaction.account_id))
    goal = SavingsGoal(
        name="Vakantie",
        target_amount=D("5000.00"),
        target_date=date(2027, 6, 1),
        account_id=account_id,
    )
    session.add(goal)
    session.commit()
    p = goal_progress(session, goal, today=date(2026, 12, 17))
    assert (p.current_amount, p.source, p.as_of) == (D("3000.00"), "account", date(2026, 12, 1))
    assert p.remaining == D("2000.00")
    assert p.percent == D("60.0")
    assert p.months_left == 6
    assert p.required_per_month == D("333.34")  # naar boven afgerond


@pytest.mark.db
def test_savings_goal_manual_and_reached(session: Session) -> None:
    goal = SavingsGoal(name="Buffer", target_amount=D("1000.00"), manual_amount=D("1500.00"))
    session.add(goal)
    session.commit()
    p = goal_progress(session, goal, today=date(2026, 12, 17))
    assert (p.percent, p.remaining, p.required_per_month) == (D("100.0"), D("0.00"), None)


@pytest.mark.db
def test_cli_process(session: Session, capsys: pytest.CaptureFixture[str]) -> None:
    from app.cli import main

    load(session, [Row(date(2026, 12, 1), "-45,20", "ALDI")])
    tx = session.scalars(select(Transaction)).one()
    tx.category_id = tx.category_source = None
    session.commit()
    assert main(["process"]) == 0
    assert "1 categorie(ën) gewijzigd" in capsys.readouterr().out


@pytest.mark.db
def test_word_rules_match_whole_words_only(session: Session) -> None:
    load(
        session,
        [
            Row(date(2026, 12, 24), "2.500,00", "OVERSCHRIJVING VAN WERKGEVER", message="Loon"),
            Row(date(2026, 12, 2), "-12,00", "SPAR GENT"),
            Row(date(2026, 12, 3), "-12,00", "SPARKLING WINES"),
            Row(date(2026, 12, 4), "40,00", "VERKOOP BALLOON"),
        ],
    )
    assert category_of(session, "OVERSCHRIJVING VAN WERKGEVER") == "Loon & uitkeringen"
    assert category_of(session, "SPAR GENT") == "Boodschappen"
    assert category_of(session, "SPARKLING WINES") is None
    assert category_of(session, "VERKOOP BALLOON") is None
