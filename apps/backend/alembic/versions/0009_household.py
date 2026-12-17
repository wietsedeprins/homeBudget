"""Gezinsanalyse: gezinsleden, hun rekeningnummers, eigenaar per rekening, verdeelmodus.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-17 21:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "household_members",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("split_percent", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "split_percent IS NULL OR (split_percent >= 0 AND split_percent <= 100)",
            name=op.f("ck_household_members_split_percent_range"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_household_members")),
        sa.UniqueConstraint("name", name=op.f("uq_household_members_name")),
    )
    op.create_table(
        "household_member_ibans",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("member_id", sa.Integer(), nullable=False),
        sa.Column("iban_hmac", sa.String(length=64), nullable=False),
        sa.Column("iban_masked", sa.String(length=34), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["member_id"],
            ["household_members.id"],
            name=op.f("fk_household_member_ibans_member_id_household_members"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_household_member_ibans")),
        sa.UniqueConstraint("iban_hmac", name=op.f("uq_household_member_ibans_iban_hmac")),
    )
    op.create_index(
        op.f("ix_household_member_ibans_member_id"), "household_member_ibans", ["member_id"]
    )
    op.create_table(
        "household_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("split_mode", sa.String(length=10), server_default="equal", nullable=False),
        sa.CheckConstraint("id = 1", name=op.f("ck_household_settings_single_row")),
        sa.CheckConstraint(
            "split_mode IN ('equal', 'fixed', 'income')",
            name=op.f("ck_household_settings_split_mode_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_household_settings")),
    )
    op.execute("INSERT INTO household_settings (id, split_mode) VALUES (1, 'equal')")
    op.add_column("accounts", sa.Column("owner_member_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_accounts_owner_member_id_household_members"),
        "accounts",
        "household_members",
        ["owner_member_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_accounts_owner_member_id_household_members"), "accounts", type_="foreignkey"
    )
    op.drop_column("accounts", "owner_member_id")
    op.drop_table("household_settings")
    op.drop_index(op.f("ix_household_member_ibans_member_id"), "household_member_ibans")
    op.drop_table("household_member_ibans")
    op.drop_table("household_members")
