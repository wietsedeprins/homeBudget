"""Finance Engine-API: categorieën, regels, terugkerende betalingen, budgetten, spaardoelen en
samenvattingen. Wijzigt enkel lokale gegevens, nooit iets bij de bank."""

import re
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.analytics.budgets import budget_status
from app.analytics.categorization import categorize
from app.analytics.engine import process_all
from app.analytics.recurring import detect_recurring
from app.analytics.savings import SavingsProgress, all_progress, goal_progress
from app.analytics.summaries import (
    add_months,
    latest_month,
    monthly_series,
    monthly_summary,
    parse_month,
)
from app.api.scope import OptionalScopeDep, ScopeDep
from app.core.identifiers import iban_hmac, normalize_iban
from app.core.masking import mask_iban
from app.db.session import get_session
from app.models import (
    Account,
    Budget,
    CategorizationRule,
    Category,
    Import,
    RecurringTransaction,
    SavingsGoal,
    Transaction,
)
from app.schemas.banking import TransactionOut
from app.schemas.finance import (
    BudgetCreate,
    BudgetOut,
    BudgetStatusOut,
    BudgetUpdate,
    CategorizeResult,
    CategoryCreate,
    CategoryOut,
    CategoryTotalOut,
    CategoryUpdate,
    DataFreshness,
    MonthlySummaryOut,
    MonthStr,
    MonthTotalsOut,
    RecurringOut,
    RecurringUpdate,
    RuleCreate,
    RuleOut,
    RuleUpdate,
    SavingsGoalCreate,
    SavingsGoalOut,
    SavingsGoalUpdate,
    SeriesOut,
    TransactionCategoryUpdate,
)

router = APIRouter(tags=["finance"])
SessionDep = Annotated[Session, Depends(get_session)]
MonthQuery = Annotated[MonthStr | None, Query(description="Maand als JJJJ-MM")]
_IBAN_RE = r"^[A-Z]{2}\d{2}[A-Z0-9]{8,30}$"


def _get_or_404[T](session: Session, model: type[T], obj_id: int, label: str) -> T:
    obj = session.get(model, obj_id)
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{label} niet gevonden")
    return obj


def _commit_or_409(session: Session, message: str) -> None:
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, message) from exc


def _resolve_month(month: str | None, session: Session) -> date:
    if month:
        return parse_month(month)
    return latest_month(session) or date.today().replace(day=1)


def data_freshness(session: Session) -> DataFreshness:
    first, last = session.execute(
        select(func.min(Transaction.booking_date), func.max(Transaction.booking_date))
    ).one()
    last_import = session.scalar(
        select(func.max(Import.created_at)).where(Import.status == "completed")
    )
    return DataFreshness(
        first_transaction_date=first,
        last_transaction_date=last,
        last_import_at=last_import.isoformat() if last_import else None,
    )


# --- Categorieën ----------------------------------------------------------------------------
@router.get("/categories", response_model=list[CategoryOut])
def list_categories(session: SessionDep) -> list[Category]:
    return list(session.scalars(select(Category).order_by(Category.kind, Category.name)))


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(body: CategoryCreate, session: SessionDep) -> Category:
    category = Category(**body.model_dump())
    session.add(category)
    _commit_or_409(session, "Er bestaat al een categorie met die naam")
    return category


@router.patch("/categories/{category_id}", response_model=CategoryOut)
def update_category(category_id: int, body: CategoryUpdate, session: SessionDep) -> Category:
    category = _get_or_404(session, Category, category_id, "Categorie")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(category, field, value)
    _commit_or_409(session, "Er bestaat al een categorie met die naam")
    return category


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(category_id: int, session: SessionDep) -> Response:
    category = _get_or_404(session, Category, category_id, "Categorie")
    if category.is_system:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Standaardcategorieën kunnen niet weg")
    session.delete(category)
    session.flush()
    process_all(session)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Regels ---------------------------------------------------------------------------------
def _rule_out(rule: CategorizationRule) -> RuleOut:
    out = RuleOut.model_validate(rule)
    if rule.field == "counterparty_iban":
        out.pattern = rule.label or "****"
    return out


@router.get("/rules", response_model=list[RuleOut])
def list_rules(session: SessionDep) -> list[RuleOut]:
    rules = session.scalars(
        select(CategorizationRule).order_by(
            CategorizationRule.priority.desc(), CategorizationRule.id
        )
    )
    return [_rule_out(r) for r in rules]


@router.post("/rules", response_model=RuleOut, status_code=status.HTTP_201_CREATED)
def create_rule(body: RuleCreate, session: SessionDep) -> RuleOut:
    _get_or_404(session, Category, body.category_id, "Categorie")
    values = body.model_dump()
    if body.field == "counterparty_iban":
        iban = normalize_iban(body.pattern)
        if not re.match(_IBAN_RE, iban):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Ongeldig IBAN")
        values.update(pattern=iban_hmac(iban), label=mask_iban(iban), match_type="equals")
    rule = CategorizationRule(**values)
    session.add(rule)
    session.flush()
    process_all(session)
    return _rule_out(rule)


@router.patch("/rules/{rule_id}", response_model=RuleOut)
def update_rule(rule_id: int, body: RuleUpdate, session: SessionDep) -> RuleOut:
    rule = _get_or_404(session, CategorizationRule, rule_id, "Regel")
    changes = body.model_dump(exclude_unset=True)
    if "category_id" in changes:
        _get_or_404(session, Category, changes["category_id"], "Categorie")
    for field, value in changes.items():
        setattr(rule, field, value)
    session.flush()
    process_all(session)
    return _rule_out(rule)


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(rule_id: int, session: SessionDep) -> Response:
    session.delete(_get_or_404(session, CategorizationRule, rule_id, "Regel"))
    session.flush()
    process_all(session)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/categorize", response_model=CategorizeResult)
def run_categorization(session: SessionDep) -> CategorizeResult:
    """Herbereken categorieën en terugkerende betalingen (handmatige keuzes blijven)."""
    result = process_all(session)
    return CategorizeResult(
        categorized_changed=result.categorized_changed, recurring_found=result.recurring_found
    )


# --- Categorie van een verrichting ----------------------------------------------------------
@router.patch("/transactions/{transaction_id}", response_model=TransactionOut)
def set_transaction_category(
    transaction_id: int, body: TransactionCategoryUpdate, session: SessionDep
) -> Transaction:
    tx = _get_or_404(session, Transaction, transaction_id, "Verrichting")
    if body.category_id is None:
        tx.category_id, tx.category_source, tx.rule_id = None, None, None
        session.flush()
        categorize(session, [tx.id])
    else:
        _get_or_404(session, Category, body.category_id, "Categorie")
        tx.category_id, tx.category_source, tx.rule_id = body.category_id, "manual", None

    if body.create_rule and body.category_id is not None:
        if tx.counterparty_iban_hmac:
            rule = CategorizationRule(
                category_id=body.category_id,
                field="counterparty_iban",
                match_type="equals",
                pattern=tx.counterparty_iban_hmac,
                label=tx.counterparty_iban_masked,
            )
        elif tx.counterparty:
            rule = CategorizationRule(
                category_id=body.category_id,
                field="counterparty",
                match_type="equals",
                pattern=tx.counterparty[:200],
            )
        else:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Geen tegenpartij om een regel van te maken; maak de regel handmatig",
            )
        session.add(rule)
    session.flush()
    process_all(session)
    session.refresh(tx)
    return tx


# --- Terugkerende betalingen ----------------------------------------------------------------
@router.get("/recurring", response_model=list[RecurringOut])
def list_recurring(
    session: SessionDep,
    scope: OptionalScopeDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> list[RecurringTransaction]:
    query = select(RecurringTransaction).order_by(RecurringTransaction.next_expected_date)
    if scope is not None:
        query = query.where(scope.clause(RecurringTransaction.account_id))
    if status_filter:
        query = query.where(RecurringTransaction.status == status_filter)
    else:
        query = query.where(RecurringTransaction.status != "ignored")
    return list(session.scalars(query))


@router.patch("/recurring/{recurring_id}", response_model=RecurringOut)
def update_recurring(
    recurring_id: int, body: RecurringUpdate, session: SessionDep
) -> RecurringTransaction:
    record = _get_or_404(session, RecurringTransaction, recurring_id, "Terugkerende betaling")
    record.status = body.status
    session.flush()
    detect_recurring(session)
    session.commit()
    session.refresh(record)
    return record


# --- Budgetten ------------------------------------------------------------------------------
@router.get("/budgets", response_model=list[BudgetOut])
def list_budgets(session: SessionDep) -> list[Budget]:
    return list(session.scalars(select(Budget).order_by(Budget.category_id, Budget.start_month)))


@router.post("/budgets", response_model=BudgetOut, status_code=status.HTTP_201_CREATED)
def create_budget(body: BudgetCreate, session: SessionDep) -> Budget:
    category = _get_or_404(session, Category, body.category_id, "Categorie")
    if category.kind != "expense":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Budgetten enkel voor uitgavencategorieën")
    start = parse_month(body.start_month)
    end = parse_month(body.end_month) if body.end_month else None
    if end is not None and end < start:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Eindmaand ligt vóór startmaand")
    budget = Budget(
        category_id=body.category_id, amount=body.amount, start_month=start, end_month=end
    )
    session.add(budget)
    _commit_or_409(session, "Er bestaat al een budget voor deze categorie vanaf die maand")
    return budget


@router.patch("/budgets/{budget_id}", response_model=BudgetOut)
def update_budget(budget_id: int, body: BudgetUpdate, session: SessionDep) -> Budget:
    budget = _get_or_404(session, Budget, budget_id, "Budget")
    changes = body.model_dump(exclude_unset=True)
    if "amount" in changes:
        budget.amount = changes["amount"]
    if "end_month" in changes:
        end = parse_month(changes["end_month"]) if changes["end_month"] else None
        if end is not None and end < budget.start_month:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Eindmaand ligt vóór startmaand"
            )
        budget.end_month = end
    session.commit()
    return budget


@router.delete("/budgets/{budget_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_budget(budget_id: int, session: SessionDep) -> Response:
    session.delete(_get_or_404(session, Budget, budget_id, "Budget"))
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/budgets/status", response_model=list[BudgetStatusOut])
def get_budget_status(
    session: SessionDep, scope: ScopeDep, month: MonthQuery = None
) -> list[BudgetStatusOut]:
    return [
        BudgetStatusOut(**vars(s))
        for s in budget_status(session, _resolve_month(month, session), scope)
    ]


# --- Spaardoelen ----------------------------------------------------------------------------
def _goal_out(p: SavingsProgress) -> SavingsGoalOut:
    g = p.goal
    return SavingsGoalOut(
        id=g.id,
        name=g.name,
        target_amount=g.target_amount,
        currency=g.currency,
        target_date=g.target_date,
        account_id=g.account_id,
        current_amount=p.current_amount,
        source=p.source,  # type: ignore[arg-type]
        as_of=p.as_of,
        remaining=p.remaining,
        percent=p.percent,
        months_left=p.months_left,
        required_per_month=p.required_per_month,
    )


def _check_account(session: Session, account_id: int | None) -> None:
    if account_id is not None:
        _get_or_404(session, Account, account_id, "Rekening")


@router.get("/savings-goals", response_model=list[SavingsGoalOut])
def list_goals(session: SessionDep) -> list[SavingsGoalOut]:
    return [_goal_out(p) for p in all_progress(session, date.today())]


@router.post("/savings-goals", response_model=SavingsGoalOut, status_code=status.HTTP_201_CREATED)
def create_goal(body: SavingsGoalCreate, session: SessionDep) -> SavingsGoalOut:
    _check_account(session, body.account_id)
    goal = SavingsGoal(**body.model_dump())
    session.add(goal)
    session.commit()
    return _goal_out(goal_progress(session, goal, date.today()))


@router.patch("/savings-goals/{goal_id}", response_model=SavingsGoalOut)
def update_goal(goal_id: int, body: SavingsGoalUpdate, session: SessionDep) -> SavingsGoalOut:
    goal = _get_or_404(session, SavingsGoal, goal_id, "Spaardoel")
    changes = body.model_dump(exclude_unset=True)
    for required in ("name", "target_amount"):
        if required in changes and changes[required] is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{required} is verplicht")
    _check_account(session, changes.get("account_id"))
    if changes.get("manual_amount") is not None and changes["manual_amount"] < 0:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Bedrag moet 0 of meer zijn")
    for field, value in changes.items():
        setattr(goal, field, value)
    session.commit()
    return _goal_out(goal_progress(session, goal, date.today()))


@router.delete("/savings-goals/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_goal(goal_id: int, session: SessionDep) -> Response:
    session.delete(_get_or_404(session, SavingsGoal, goal_id, "Spaardoel"))
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Samenvattingen -------------------------------------------------------------------------
@router.get("/summary/monthly", response_model=MonthlySummaryOut)
def get_monthly_summary(
    session: SessionDep,
    scope: ScopeDep,
    month: MonthQuery = None,
    currency: Annotated[str, Query(pattern=r"^[A-Z]{3}$")] = "EUR",
) -> MonthlySummaryOut:
    current_month = _resolve_month(month, session)
    current = monthly_summary(session, current_month, currency, scope)
    previous = monthly_summary(session, add_months(current_month, -1), currency, scope)
    prev_by_key = {(c.category_id, c.kind): c.total for c in previous.categories}
    zero = previous.income * 0
    categories = [
        CategoryTotalOut(
            category_id=c.category_id,
            name=c.name,
            kind=c.kind,
            total=c.total,
            count=c.count,
            previous_total=prev_by_key.get((c.category_id, c.kind), zero),
            change=c.total - prev_by_key.get((c.category_id, c.kind), zero),
        )
        for c in current.categories
    ]
    return MonthlySummaryOut(
        month=current.month,
        currency=currency,
        income=current.income,
        expenses=current.expenses,
        net=current.net,
        transfers=current.transfers,
        transaction_count=current.transaction_count,
        uncategorized_count=current.uncategorized_count,
        previous_month=previous.month,
        previous_income=previous.income,
        previous_expenses=previous.expenses,
        categories=categories,
        data=data_freshness(session),
    )


@router.get("/summary/series", response_model=SeriesOut)
def get_series(
    session: SessionDep,
    scope: ScopeDep,
    end_month: MonthQuery = None,
    months: Annotated[int, Query(ge=1, le=60)] = 12,
    currency: Annotated[str, Query(pattern=r"^[A-Z]{3}$")] = "EUR",
) -> SeriesOut:
    series = monthly_series(session, _resolve_month(end_month, session), months, currency, scope)
    return SeriesOut(
        currency=currency,
        months=[MonthTotalsOut(**vars(m)) for m in series],
        data=data_freshness(session),
    )
