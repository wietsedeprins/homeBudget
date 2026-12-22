"""Publieke dienst (Sprint 12): e-mail en tweestapsverificatie, eenmalige tokens, plannen,
abonnementen en betalingslogboek.

Revision ID: 0011
Revises: 0010
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "financeos_app"
TZ = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.add_column("users", sa.Column("email", sa.String(254), nullable=True))
    op.add_column("users", sa.Column("email_verified_at", TZ, nullable=True))
    op.add_column("users", sa.Column("totp_secret", sa.String(200), nullable=True))
    op.add_column("users", sa.Column("totp_enabled_at", TZ, nullable=True))
    op.add_column("users", sa.Column("totp_last_step", sa.BigInteger(), nullable=True))
    op.add_column("users", sa.Column("recovery_codes", postgresql.JSONB(), nullable=True))
    op.create_unique_constraint(op.f("uq_users_email"), "users", ["email"])

    op.create_table(
        "auth_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE", name="fk_auth_tokens_user_id_users"),
            nullable=False,
        ),
        sa.Column("purpose", sa.String(20), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", TZ, server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", TZ, nullable=False),
        sa.Column("used_at", TZ, nullable=True),
        sa.UniqueConstraint("token_hash", name="uq_auth_tokens_token_hash"),
        sa.CheckConstraint(
            "purpose IN ('verify_email', 'reset_password', 'totp_login')",
            name="ck_auth_tokens_purpose_valid",
        ),
    )
    op.create_index("ix_auth_tokens_user_id", "auth_tokens", ["user_id"])

    plans = op.create_table(
        "plans",
        sa.Column("code", sa.String(20), primary_key=True),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("price_month", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(3), server_default="EUR", nullable=False),
        sa.Column("max_users", sa.Integer(), nullable=False),
        sa.Column("max_accounts", sa.Integer(), nullable=True),
        sa.Column("is_public", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    # Startprijzen (aanpasbaar in de database); de proef heeft de limieten van Plus.
    op.bulk_insert(
        plans,
        [
            {
                "code": "trial",
                "name": "Proefperiode",
                "price_month": "0.00",
                "currency": "EUR",
                "max_users": 6,
                "max_accounts": None,
                "is_public": False,
                "sort_order": 0,
            },
            {
                "code": "basis",
                "name": "Basis",
                "price_month": "3.00",
                "currency": "EUR",
                "max_users": 2,
                "max_accounts": 4,
                "is_public": True,
                "sort_order": 1,
            },
            {
                "code": "plus",
                "name": "Plus",
                "price_month": "6.00",
                "currency": "EUR",
                "max_users": 6,
                "max_accounts": None,
                "is_public": True,
                "sort_order": 2,
            },
        ],
    )

    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "household_id",
            sa.Integer(),
            sa.ForeignKey(
                "households.id", ondelete="CASCADE", name="fk_subscriptions_household_id_households"
            ),
            nullable=False,
        ),
        sa.Column(
            "plan_code",
            sa.String(20),
            sa.ForeignKey("plans.code", name="fk_subscriptions_plan_code_plans"),
            nullable=False,
        ),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("trial_ends_at", TZ, nullable=True),
        sa.Column("current_period_end", TZ, nullable=True),
        sa.Column(
            "pending_plan_code",
            sa.String(20),
            sa.ForeignKey("plans.code", name="fk_subscriptions_pending_plan_code_plans"),
            nullable=True,
        ),
        sa.Column("mollie_customer_id", sa.String(40), nullable=True),
        sa.Column("mollie_subscription_id", sa.String(40), nullable=True),
        sa.Column("created_at", TZ, server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", TZ, server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("household_id", name="uq_subscriptions_household_id"),
        sa.UniqueConstraint("mollie_customer_id", name="uq_subscriptions_mollie_customer_id"),
        sa.CheckConstraint(
            "status IN ('trialing', 'active', 'past_due', 'canceled', 'expired')",
            name="ck_subscriptions_status_valid",
        ),
    )

    op.create_table(
        "billing_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "household_id",
            sa.Integer(),
            sa.ForeignKey(
                "households.id",
                ondelete="CASCADE",
                name="fk_billing_events_household_id_households",
            ),
            nullable=False,
        ),
        sa.Column("provider_ref", sa.String(40), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("created_at", TZ, server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_billing_events_household_id", "billing_events", ["household_id"])

    # Row Level Security zoals in 0010: de webhook zet eerst het gezin uit de (bij Mollie
    # opgevraagde) betaling.
    for table in ("subscriptions", "billing_events"):
        op.alter_column(table, "household_id", server_default=sa.text("app_current_household()"))
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (household_id = app_current_household()) "
            "WITH CHECK (household_id = app_current_household())"
        )

    # Rechten van de app-rol (tabellen van na 0010 vallen onder ALTER DEFAULT PRIVILEGES,
    # maar dat geldt enkel voor tabellen van dezelfde eigenaar: expliciet zetten).
    op.execute(
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON auth_tokens, subscriptions, billing_events "
        f"TO {APP_ROLE}"
    )
    op.execute(f"GRANT SELECT ON plans TO {APP_ROLE}")
    op.execute(f"REVOKE INSERT, UPDATE, DELETE ON plans FROM {APP_ROLE}")
    op.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP_ROLE}")


def downgrade() -> None:
    for table in ("subscriptions", "billing_events"):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
    op.drop_index("ix_billing_events_household_id", table_name="billing_events")
    op.drop_table("billing_events")
    op.drop_table("subscriptions")
    op.drop_table("plans")
    op.drop_index("ix_auth_tokens_user_id", table_name="auth_tokens")
    op.drop_table("auth_tokens")
    op.drop_constraint(op.f("uq_users_email"), "users", type_="unique")
    for column in (
        "recovery_codes",
        "totp_last_step",
        "totp_enabled_at",
        "totp_secret",
        "email_verified_at",
        "email",
    ):
        op.drop_column("users", column)
