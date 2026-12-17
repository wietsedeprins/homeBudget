"""API-schema's voor de Finance Engine. Bedragen zijn ``Decimal`` (JSON: string)."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

MonthStr = Annotated[str, StringConstraints(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]
PositiveMoney = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]
Money = Annotated[Decimal, Field(max_digits=14, decimal_places=2)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
HexColor = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
CategoryKind = Literal["income", "expense", "transfer"]


# --- Categorieën ----------------------------------------------------------------------------
class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    kind: CategoryKind
    color: str | None
    is_system: bool


class CategoryCreate(BaseModel):
    name: Name
    kind: CategoryKind
    color: HexColor | None = None


class CategoryUpdate(BaseModel):
    name: Name | None = None
    color: HexColor | None = None


# --- Regels ---------------------------------------------------------------------------------
RuleField = Literal["description", "counterparty", "counterparty_iban", "free_message"]


class RuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int
    field: RuleField
    match_type: Literal["contains", "equals", "starts_with", "word"]
    # Voor counterparty_iban: de gemaskeerde vorm; de HMAC wordt nooit teruggegeven.
    pattern: str
    amount_sign: Literal["any", "credit", "debit"]
    priority: int
    is_active: bool
    is_system: bool


class RuleCreate(BaseModel):
    category_id: int
    field: RuleField
    match_type: Literal["contains", "equals", "starts_with", "word"] = "contains"
    pattern: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
    amount_sign: Literal["any", "credit", "debit"] = "any"
    priority: Annotated[int, Field(ge=0, le=1000)] = 100


class RuleUpdate(BaseModel):
    category_id: int | None = None
    priority: Annotated[int, Field(ge=0, le=1000)] | None = None
    is_active: bool | None = None


class CategorizeResult(BaseModel):
    categorized_changed: int
    recurring_found: int


# --- Transacties ----------------------------------------------------------------------------
class TransactionCategoryUpdate(BaseModel):
    """``category_id=None`` zet de verrichting terug op automatisch."""

    category_id: int | None
    create_rule: bool = False


# --- Terugkerende betalingen ----------------------------------------------------------------
class RecurringOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    name: str
    category_id: int | None
    frequency: Literal["weekly", "monthly", "quarterly", "yearly"]
    average_amount: Decimal
    last_amount: Decimal
    previous_amount: Decimal | None
    price_changed: bool
    currency: str
    occurrences: int
    first_date: date
    last_date: date
    next_expected_date: date
    status: Literal["detected", "confirmed", "ignored"]


class RecurringUpdate(BaseModel):
    status: Literal["detected", "confirmed", "ignored"]


# --- Budgetten ------------------------------------------------------------------------------
class BudgetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int
    amount: Decimal
    currency: str
    start_month: date
    end_month: date | None


class BudgetCreate(BaseModel):
    category_id: int
    amount: PositiveMoney
    start_month: MonthStr
    end_month: MonthStr | None = None


class BudgetUpdate(BaseModel):
    amount: PositiveMoney | None = None
    end_month: MonthStr | None = None


class BudgetStatusOut(BaseModel):
    budget_id: int
    category_id: int
    category_name: str
    month: date
    currency: str
    amount: Decimal
    spent: Decimal
    remaining: Decimal
    percent_used: Decimal
    status: Literal["ok", "warning", "over"]


# --- Spaardoelen ----------------------------------------------------------------------------
class SavingsGoalCreate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    target_amount: PositiveMoney
    target_date: date | None = None
    account_id: int | None = None
    manual_amount: Money | None = None

    @field_validator("manual_amount")
    @classmethod
    def _non_negative(cls, v: Decimal | None) -> Decimal | None:
        if v is not None and v < 0:
            raise ValueError("moet 0 of meer zijn")
        return v


class SavingsGoalUpdate(BaseModel):
    name: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
        | None
    ) = None
    target_amount: PositiveMoney | None = None
    target_date: date | None = None
    account_id: int | None = None
    manual_amount: Money | None = None


class SavingsGoalOut(BaseModel):
    id: int
    name: str
    target_amount: Decimal
    currency: str
    target_date: date | None
    account_id: int | None
    current_amount: Decimal
    source: Literal["account", "manual", "none"]
    as_of: date | None
    remaining: Decimal
    percent: Decimal
    months_left: int | None
    required_per_month: Decimal | None


# --- Samenvattingen -------------------------------------------------------------------------
class DataFreshness(BaseModel):
    """Altijd meegeven: over welke periode gaan de cijfers en hoe recent is de import."""

    first_transaction_date: date | None
    last_transaction_date: date | None
    last_import_at: str | None


class CategoryTotalOut(BaseModel):
    category_id: int | None
    name: str
    kind: str
    total: Decimal
    count: int
    previous_total: Decimal
    change: Decimal


class MonthlySummaryOut(BaseModel):
    month: date
    currency: str
    income: Decimal
    expenses: Decimal
    net: Decimal
    transfers: Decimal
    transaction_count: int
    uncategorized_count: int
    previous_month: date
    previous_income: Decimal
    previous_expenses: Decimal
    categories: list[CategoryTotalOut]
    data: DataFreshness


class MonthTotalsOut(BaseModel):
    month: date
    income: Decimal
    expenses: Decimal
    net: Decimal


class SeriesOut(BaseModel):
    currency: str
    months: list[MonthTotalsOut]
    data: DataFreshness
