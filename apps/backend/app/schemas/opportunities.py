"""Besparingskansen (Sprint 6). Bedragen als ``Decimal`` → string in JSON, nooit float."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    label: str
    amount: Decimal | None
    text: str | None


class OpportunityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    kind: str
    title: str
    explanation: str
    confidence: Literal["high", "medium", "low"]
    monthly_saving: Decimal | None
    yearly_saving: Decimal | None
    currency: str
    evidence: list[EvidenceOut]
    link: str
    dismissed: bool


class OpportunityReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    scope_label: str
    period_start: date | None
    period_end: date | None
    last_transaction_date: date | None
    currency: str
    total_yearly: Decimal
    opportunities: list[OpportunityOut]
    dismissed_count: int
    method: list[str]


class DismissIn(BaseModel):
    key: str = Field(min_length=1, max_length=200)
