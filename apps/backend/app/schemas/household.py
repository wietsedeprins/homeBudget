"""Gezinsanalyse (Sprint 8). Bedragen als ``Decimal`` → string in JSON, nooit float."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SplitMode = Literal["equal", "fixed", "income"]


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MemberIbanOut(_Out):
    id: int
    iban_masked: str


class MemberOut(_Out):
    id: int
    name: str
    split_percent: Decimal | None
    account_ids: list[int]
    ibans: list[MemberIbanOut]


class HouseholdOut(BaseModel):
    split_mode: SplitMode
    members: list[MemberOut]


def _clean_name(value: str | None) -> str | None:
    if value is None:
        return None
    value = " ".join(value.split())
    if not value:
        raise ValueError("Naam mag niet leeg zijn.")
    return value


class MemberIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    split_percent: Decimal | None = Field(default=None, ge=0, le=100, decimal_places=2)

    _name = field_validator("name")(classmethod(lambda cls, v: _clean_name(v)))


class MemberUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    split_percent: Decimal | None = Field(default=None, ge=0, le=100, decimal_places=2)

    _name = field_validator("name")(classmethod(lambda cls, v: _clean_name(v)))


class MemberIbanIn(BaseModel):
    iban: str = Field(min_length=15, max_length=42)


class SettingsIn(BaseModel):
    split_mode: SplitMode


class CategoryAmountOut(_Out):
    name: str
    amount: Decimal


class GroupSummaryOut(_Out):
    key: str
    label: str
    member_id: int | None
    account_count: int
    income: Decimal
    expenses: Decimal
    net: Decimal
    top_categories: list[CategoryAmountOut]


class HouseholdOverviewOut(_Out):
    month: date | None
    currency: str
    groups: list[GroupSummaryOut]
    total: GroupSummaryOut | None
    member_count: int
    method: list[str]


class GroupRef(BaseModel):
    key: str
    label: str


class CategoryTrendOut(_Out):
    name: str
    monthly: list[Decimal]
    total: Decimal
    average: Decimal
    by_group: dict[str, Decimal]


class HouseholdCategoriesOut(BaseModel):
    months: list[date]
    currency: str
    groups: list[GroupRef]
    categories: list[CategoryTrendOut]
    monthly_totals: list[Decimal]
    total: Decimal


class MemberShareOut(_Out):
    member_id: int
    name: str
    share_percent: Decimal
    contributed: Decimal
    expected: Decimal
    difference: Decimal


class SplitMonthOut(_Out):
    month: date
    joint_expenses: Decimal
    other_deposits: Decimal
    mode_used: SplitMode
    members: list[MemberShareOut]


class SplitReportOut(_Out):
    mode: SplitMode
    mode_label: str
    currency: str
    joint_account_count: int
    months: list[SplitMonthOut]
    totals: list[MemberShareOut]
    joint_expenses: Decimal
    notes: list[str]
    method: list[str]
