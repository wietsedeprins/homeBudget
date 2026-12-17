"""Cashflowvoorspelling (Sprint 7). Bedragen als ``Decimal`` → string in JSON, nooit float."""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ForecastPointOut(_Out):
    date: date
    balance: Decimal


class ForecastEventOut(_Out):
    date: date
    account_id: int
    account_label: str
    name: str
    amount: Decimal
    currency: str
    frequency: str


class AccountForecastOut(_Out):
    account_id: int
    label: str
    kind: str
    currency: str
    start_date: date
    start_balance: Decimal
    expected_income: Decimal
    expected_fixed: Decimal
    expected_variable: Decimal
    variable_per_month: Decimal
    end_balance: Decimal
    lowest_balance: Decimal
    lowest_date: date
    threshold: Decimal
    threshold_is_default: bool
    below_threshold_date: date | None


class ForecastWarningOut(_Out):
    account_id: int
    account_label: str
    date: date
    balance: Decimal
    threshold: Decimal
    currency: str


class SkippedAccountOut(_Out):
    label: str
    reason: str


class ForecastReportOut(_Out):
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
    points: list[ForecastPointOut]
    accounts: list[AccountForecastOut]
    events: list[ForecastEventOut]
    warnings: list[ForecastWarningOut]
    skipped: list[SkippedAccountOut]
    method: list[str]
