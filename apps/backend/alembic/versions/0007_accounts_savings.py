"""Rekeningbeheer (soort, verbergen) en verborgen besparingskansen.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-17 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "accounts",
        sa.Column("kind", sa.String(length=10), server_default="checking", nullable=False),
    )
    op.add_column(
        "accounts",
        sa.Column("is_hidden", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_accounts_kind_valid"),
        "accounts",
        "kind IN ('checking', 'savings', 'joint', 'other')",
    )
    op.create_table(
        "insight_dismissals",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=200), nullable=False),
        sa.Column(
            "dismissed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_insight_dismissals")),
        sa.UniqueConstraint("key", name=op.f("uq_insight_dismissals_key")),
    )


def downgrade() -> None:
    op.drop_table("insight_dismissals")
    op.drop_constraint(op.f("ck_accounts_kind_valid"), "accounts", type_="check")
    op.drop_column("accounts", "is_hidden")
    op.drop_column("accounts", "kind")
