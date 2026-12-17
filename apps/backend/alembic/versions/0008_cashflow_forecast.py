"""Cashflowvoorspelling: waarschuwingsdrempel per rekening.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-17 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "accounts",
        sa.Column("low_balance_threshold", sa.Numeric(precision=14, scale=2), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("accounts", "low_balance_threshold")
