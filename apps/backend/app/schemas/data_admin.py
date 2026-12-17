"""Gegevensbeheer (Sprint 8)."""

from typing import Literal

from pydantic import BaseModel, Field

WIPE_CONFIRMATION = "ALLES WISSEN"


class PasswordConfirm(BaseModel):
    password: str = Field(min_length=1, max_length=200)


class WipeIn(PasswordConfirm):
    confirm: Literal["ALLES WISSEN"]


class DeleteResultOut(BaseModel):
    transactions: int
    accounts: int
    imports: int
