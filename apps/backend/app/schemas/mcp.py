"""Antwoorden voor de MCP-server: geminimaliseerd (geen IBAN's, geen vrije mededelingen) en
altijd met de periode en de datum van de laatste import."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

SOURCE_NOTE = (
    "FinanceOS: laatst geïmporteerde KBC-gegevens, geen live saldo. Bedragen zijn exact "
    "berekend door FinanceOS; neem ze over en reken ze niet opnieuw uit."
)


class Meta(BaseModel):
    note: str = SOURCE_NOTE
    period_start: date | None
    period_end: date | None
    first_transaction_date: date | None
    last_transaction_date: date | None
    last_import_at: str | None
    generated_at: datetime


class AccountBalance(BaseModel):
    name: str | None
    iban_masked: str
    currency: str
    last_balance: Decimal | None
    last_balance_date: date | None
    transaction_count: int


class CurrencyTotal(BaseModel):
    currency: str
    total: Decimal
    accounts_included: int
    accounts_without_balance: int


class BalancesOut(BaseModel):
    meta: Meta
    accounts: list[AccountBalance]
    totals: list[CurrencyTotal]


class TransactionItem(BaseModel):
    date: date
    amount: Decimal
    currency: str
    counterparty: str | None
    description: str
    category: str | None
    recurring: bool


class TransactionsOut(BaseModel):
    meta: Meta
    total_matching: int
    returned: int
    income_total: Decimal
    expense_total: Decimal
    items: list[TransactionItem]


class CategoryAmount(BaseModel):
    category: str
    kind: Literal["income", "expense", "transfer"]
    total: Decimal
    previous_total: Decimal
    change: Decimal
    count: int


class MonthlySummaryMcp(BaseModel):
    meta: Meta
    month: str
    currency: str
    partial_month: bool
    income: Decimal
    expenses: Decimal
    net: Decimal
    transfers: Decimal
    previous_month: str
    previous_income: Decimal
    previous_expenses: Decimal
    previous_net: Decimal
    transaction_count: int
    uncategorized_count: int
    categories: list[CategoryAmount]


class CategorySpending(BaseModel):
    category: str
    total: Decimal
    share_percent: Decimal
    monthly_average: Decimal
    count: int


class SpendingOut(BaseModel):
    meta: Meta
    months: int
    currency: str
    total_expenses: Decimal
    categories: list[CategorySpending]


class RecurringItem(BaseModel):
    name: str
    direction: Literal["out", "in"]
    frequency: Literal["weekly", "monthly", "quarterly", "yearly"]
    category: str | None
    last_amount: Decimal
    average_amount: Decimal
    previous_amount: Decimal | None
    price_changed: bool
    monthly_equivalent: Decimal
    currency: str
    occurrences: int
    last_date: date
    next_expected_date: date
    status: Literal["detected", "confirmed"]


class RecurringOutMcp(BaseModel):
    meta: Meta
    monthly_outgoing_estimate: Decimal
    monthly_incoming_estimate: Decimal
    items: list[RecurringItem]


class BudgetItem(BaseModel):
    category: str
    amount: Decimal
    spent: Decimal
    remaining: Decimal
    percent_used: Decimal
    status: Literal["ok", "warning", "over"]
    currency: str


class BudgetsOutMcp(BaseModel):
    meta: Meta
    month: str
    budgets: list[BudgetItem]


class SavingsItem(BaseModel):
    name: str
    target_amount: Decimal
    current_amount: Decimal
    remaining: Decimal
    percent: Decimal
    source: Literal["account", "manual", "none"]
    as_of: date | None
    target_date: date | None
    months_left: int | None
    required_per_month: Decimal | None
    currency: str


class SavingsOutMcp(BaseModel):
    meta: Meta
    goals: list[SavingsItem]


class InsightItem(BaseModel):
    kind: str
    severity: Literal["info", "warning"]
    title: str
    detail: str
    figures: dict[str, str]


class InsightsOut(BaseModel):
    meta: Meta
    month: str
    insights: list[InsightItem]


class DataQuality(BaseModel):
    partial_month: bool
    uncategorized_count: int
    accounts_without_balance: int
    last_import_at: str | None


class MonthlyReportOut(BaseModel):
    meta: Meta
    month: str
    title: str
    summary: MonthlySummaryMcp
    top_expense_categories: list[CategoryAmount]
    budgets: list[BudgetItem]
    recurring_changes: list[RecurringItem]
    savings: list[SavingsItem]
    insights: list[InsightItem]
    data_quality: DataQuality
    instructions: str


class SavingsEvidence(BaseModel):
    label: str
    amount: Decimal | None
    text: str | None


class SavingsOpportunityItem(BaseModel):
    kind: str
    title: str
    explanation: str
    confidence: Literal["high", "medium", "low"]
    monthly_saving: Decimal | None
    yearly_saving: Decimal | None
    currency: str
    evidence: list[SavingsEvidence]


class SavingsOpportunitiesOut(BaseModel):
    meta: Meta
    total_yearly: Decimal
    currency: str
    hidden_by_user: int
    opportunities: list[SavingsOpportunityItem]
    method: list[str]
    instructions: str


class CashflowAccountItem(BaseModel):
    account: str
    kind: str
    start_date: date
    start_balance: Decimal
    expected_income: Decimal
    expected_fixed: Decimal
    expected_variable: Decimal
    end_balance: Decimal
    lowest_balance: Decimal
    lowest_date: date
    threshold: Decimal
    below_threshold_from: date | None


class CashflowEventItem(BaseModel):
    date: date
    account: str
    name: str
    amount: Decimal


class CashflowBalancePoint(BaseModel):
    date: date
    balance: Decimal


class CashflowForecastOut(BaseModel):
    meta: Meta
    horizon_days: int
    currency: str
    start_date: date | None
    end_date: date | None
    start_balance: Decimal
    expected_income: Decimal
    expected_fixed: Decimal
    expected_variable: Decimal
    end_balance: Decimal
    lowest_balance: Decimal
    lowest_date: date | None
    is_stale: bool
    weekly_balances: list[CashflowBalancePoint]
    accounts: list[CashflowAccountItem]
    upcoming: list[CashflowEventItem]
    upcoming_total: int
    skipped_accounts: list[str]
    method: list[str]
    instructions: str


class HouseholdTopCategory(BaseModel):
    category: str
    amount: Decimal


class HouseholdGroupItem(BaseModel):
    group: str
    account_count: int
    income: Decimal
    expenses: Decimal
    net: Decimal
    top_categories: list[HouseholdTopCategory]


class HouseholdShareItem(BaseModel):
    member: str
    share_percent: Decimal
    contributed: Decimal
    expected: Decimal
    difference: Decimal


class HouseholdCategoryItem(BaseModel):
    category: str
    total: Decimal
    monthly_average: Decimal


class HouseholdSummaryOut(BaseModel):
    meta: Meta
    month: date | None
    currency: str
    member_count: int
    groups: list[HouseholdGroupItem]
    total: HouseholdGroupItem | None
    split_mode: str
    split_months: int
    joint_expenses: Decimal
    split_totals: list[HouseholdShareItem]
    categories_months: int
    categories: list[HouseholdCategoryItem]
    notes: list[str]
    method: list[str]
    instructions: str
