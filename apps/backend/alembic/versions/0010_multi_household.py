"""Meerdere gezinnen (Sprint 11): gezinnen als tenant, gebruikers met rol, uitnodigingen,
privé/gedeelde rekeningen en Row Level Security.

- ``households``; alle bestaande gegevens gaan naar gezin 1 ("Mijn gezin").
- Elke gegevenstabel krijgt ``household_id`` met als standaardwaarde het gezin van de
  databasesessie (``app_current_household()``, uit ``SET app.household_id``).
- Unieke sleutels gelden per gezin.
- Row Level Security: de app werkt als rol ``financeos_app`` (``SET ROLE``) en ziet enkel
  rijen van het gezin van de sessie; zonder gezin ziet ze niets (fail closed).
- ``users``: gezin, rol (``admin`` | ``member``) en optioneel gekoppeld gezinslid.
- ``accounts.visibility``: ``shared`` (standaard, zoals voorheen) of ``private``.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-22 23:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "financeos_app"

# Tabellen met gezinsgegevens (RLS). audit_logs mag systeemregels zonder gezin bevatten.
TENANT_TABLES = [
    "bank_connections",
    "accounts",
    "imports",
    "transactions",
    "categories",
    "categorization_rules",
    "recurring_transactions",
    "budgets",
    "savings_goals",
    "notifications",
    "reports",
    "job_runs",
    "insight_dismissals",
    "household_members",
    "household_member_ibans",
    "household_settings",
    "audit_logs",
]

# (tabel, oude unieke sleutel, oude kolommen) → wordt (household_id, kolommen).
UNIQUES = [
    ("bank_connections", "uq_bank_connections_provider", ["provider"]),
    ("accounts", "uq_accounts_iban_hmac", ["iban_hmac"]),
    ("categories", "uq_categories_name", ["name"]),
    ("notifications", "uq_notifications_dedup_key", ["dedup_key"]),
    ("reports", "uq_reports_kind_period", ["kind", "period_start"]),
    ("insight_dismissals", "uq_insight_dismissals_key", ["key"]),
    ("household_members", "uq_household_members_name", ["name"]),
    ("household_member_ibans", "uq_household_member_ibans_iban_hmac", ["iban_hmac"]),
    ("api_tokens", "uq_api_tokens_name", ["name"]),
]

CURRENT = "app_current_household()"


def _new_unique(table: str, columns: list[str]) -> str:
    return f"uq_{table}_household_{'_'.join(columns)}"


def upgrade() -> None:
    op.execute(
        "CREATE OR REPLACE FUNCTION app_current_household() RETURNS integer "
        "LANGUAGE sql STABLE AS "
        "$$ SELECT NULLIF(current_setting('app.household_id', true), '')::integer $$"
    )
    op.create_table(
        "households",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_households")),
    )
    op.execute("INSERT INTO households (id, name) VALUES (1, 'Mijn gezin')")
    op.execute("SELECT setval(pg_get_serial_sequence('households', 'id'), 1)")

    # Gezinsgegevens: kolom toevoegen, bestaande rijen naar gezin 1, daarna standaardwaarde.
    for table in TENANT_TABLES:
        op.add_column(table, sa.Column("household_id", sa.Integer(), nullable=True))
        op.execute(f"UPDATE {table} SET household_id = 1")  # noqa: S608 – vaste namen
        if table != "audit_logs":
            op.alter_column(table, "household_id", nullable=False)
        op.alter_column(table, "household_id", server_default=sa.text(CURRENT))
        op.create_foreign_key(
            op.f(f"fk_{table}_household_id_households"),
            table,
            "households",
            ["household_id"],
            ["id"],
            ondelete="CASCADE",
        )
        op.create_index(op.f(f"ix_{table}_household_id"), table, ["household_id"])

    # household_settings: één rij per gezin in plaats van één rij in totaal.
    op.drop_constraint(
        op.f("ck_household_settings_single_row"), "household_settings", type_="check"
    )
    op.create_unique_constraint(
        "uq_household_settings_household_id", "household_settings", ["household_id"]
    )
    op.execute(
        "SELECT setval(pg_get_serial_sequence('household_settings', 'id'), "
        "(SELECT COALESCE(MAX(id), 1) FROM household_settings))"
    )

    # Gebruikers: gezin, rol, gekoppeld gezinslid.
    op.add_column("users", sa.Column("household_id", sa.Integer(), nullable=True))
    op.execute("UPDATE users SET household_id = 1")
    op.alter_column("users", "household_id", nullable=False)
    op.create_foreign_key(
        op.f("fk_users_household_id_households"),
        "users",
        "households",
        ["household_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(op.f("ix_users_household_id"), "users", ["household_id"])
    op.add_column(
        "users", sa.Column("role", sa.String(length=10), server_default="member", nullable=False)
    )
    op.execute("UPDATE users SET role = 'admin'")  # bestaande gebruikers beheren gezin 1
    op.create_check_constraint(op.f("ck_users_role_valid"), "users", "role IN ('admin', 'member')")
    op.add_column("users", sa.Column("member_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_users_member_id_household_members"),
        "users",
        "household_members",
        ["member_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_unique_constraint("uq_users_member_id", "users", ["member_id"])

    # API-tokens: per gezin en per gebruiker (Claude ziet wat die gebruiker ziet).
    op.add_column("api_tokens", sa.Column("household_id", sa.Integer(), nullable=True))
    op.execute("UPDATE api_tokens SET household_id = 1")
    op.alter_column("api_tokens", "household_id", nullable=False)
    op.create_foreign_key(
        op.f("fk_api_tokens_household_id_households"),
        "api_tokens",
        "households",
        ["household_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.add_column("api_tokens", sa.Column("user_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_api_tokens_user_id_users"),
        "api_tokens",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.execute(
        "UPDATE api_tokens SET user_id = "
        "(SELECT id FROM users WHERE household_id = 1 ORDER BY id LIMIT 1)"
    )

    for table, old, columns in UNIQUES:
        op.drop_constraint(old, table, type_="unique")
        op.create_unique_constraint(_new_unique(table, columns), table, ["household_id", *columns])

    # Rekeningen: privé of gedeeld.
    op.add_column(
        "accounts",
        sa.Column("visibility", sa.String(length=10), server_default="shared", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_accounts_visibility_valid"), "accounts", "visibility IN ('shared', 'private')"
    )

    # Uitnodigingen: eenmalige link, enkel de hash wordt bewaard.
    op.create_table(
        "invitations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("household_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("role", sa.String(length=10), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("role IN ('admin', 'member')", name=op.f("ck_invitations_role_valid")),
        sa.ForeignKeyConstraint(
            ["household_id"],
            ["households.id"],
            name=op.f("fk_invitations_household_id_households"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_invitations_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invitations")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_invitations_token_hash")),
    )
    op.create_index(op.f("ix_invitations_household_id"), "invitations", ["household_id"])

    # Sjablonen voor een nieuw gezin: de standaardcategorieën en -regels (globaal, enkel lezen).
    op.execute(
        "CREATE TABLE category_templates AS "
        "SELECT name, kind, color FROM categories WHERE is_system AND household_id = 1"
    )
    op.execute(
        "CREATE TABLE rule_templates AS "
        "SELECT c.name AS category, r.field, r.match_type, r.pattern, r.amount_sign "
        "FROM categorization_rules r JOIN categories c ON c.id = r.category_id "
        "WHERE r.is_system AND r.household_id = 1"
    )

    # Rol voor de app en Row Level Security.
    op.execute(
        "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'financeos_app') "
        "THEN CREATE ROLE financeos_app NOLOGIN; END IF; END $$"
    )
    op.execute(f"GRANT {APP_ROLE} TO CURRENT_USER")
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE "
        f"ON TABLES TO {APP_ROLE}"
    )
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO {APP_ROLE}"
    )
    grant_app_role()
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            f"USING (household_id = {CURRENT}) WITH CHECK (household_id = {CURRENT})"
        )


def grant_app_role() -> None:
    """Rechten van de app-rol (ook na een herstel: zie app/db/rls.py)."""
    op.execute(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {APP_ROLE}")
    op.execute(
        f"REVOKE INSERT, UPDATE, DELETE ON alembic_version, category_templates, "
        f"rule_templates FROM {APP_ROLE}"
    )
    op.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP_ROLE}")
    op.execute(f"GRANT EXECUTE ON FUNCTION app_current_household() TO {APP_ROLE}")


def downgrade() -> None:
    for table in TENANT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {APP_ROLE}")
    op.execute(f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {APP_ROLE}")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM {APP_ROLE}")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM {APP_ROLE}")
    op.execute(f"REVOKE USAGE ON SCHEMA public FROM {APP_ROLE}")
    op.execute("DROP TABLE rule_templates")
    op.execute("DROP TABLE category_templates")
    op.drop_index(op.f("ix_invitations_household_id"), table_name="invitations")
    op.drop_table("invitations")
    op.drop_constraint(op.f("ck_accounts_visibility_valid"), "accounts", type_="check")
    op.drop_column("accounts", "visibility")

    # Enkel gezin 1 blijft over (zoals vóór deze migratie).
    for table in reversed(TENANT_TABLES):
        op.execute(f"DELETE FROM {table} WHERE household_id IS DISTINCT FROM 1")  # noqa: S608
    op.execute("DELETE FROM api_tokens WHERE household_id <> 1")
    op.execute("DELETE FROM users WHERE household_id <> 1")
    for table, old, columns in UNIQUES:
        op.drop_constraint(_new_unique(table, columns), table, type_="unique")
        op.create_unique_constraint(old, table, columns)

    op.drop_constraint(op.f("fk_api_tokens_user_id_users"), "api_tokens", type_="foreignkey")
    op.drop_column("api_tokens", "user_id")
    op.drop_constraint(
        op.f("fk_api_tokens_household_id_households"), "api_tokens", type_="foreignkey"
    )
    op.drop_column("api_tokens", "household_id")

    op.drop_constraint("uq_users_member_id", "users", type_="unique")
    op.drop_constraint(op.f("fk_users_member_id_household_members"), "users", type_="foreignkey")
    op.drop_column("users", "member_id")
    op.drop_constraint(op.f("ck_users_role_valid"), "users", type_="check")
    op.drop_column("users", "role")
    op.drop_index(op.f("ix_users_household_id"), table_name="users")
    op.drop_constraint(op.f("fk_users_household_id_households"), "users", type_="foreignkey")
    op.drop_column("users", "household_id")

    op.drop_constraint("uq_household_settings_household_id", "household_settings", type_="unique")
    op.execute("DELETE FROM household_settings WHERE id <> 1")
    op.create_check_constraint(
        op.f("ck_household_settings_single_row"), "household_settings", "id = 1"
    )

    for table in TENANT_TABLES:
        op.drop_index(op.f(f"ix_{table}_household_id"), table_name=table)
        op.drop_constraint(op.f(f"fk_{table}_household_id_households"), table, type_="foreignkey")
        op.drop_column(table, "household_id")
    op.drop_table("households")
    op.execute("DROP FUNCTION app_current_household()")
