"""Rechten van de app-rol ``financeos_app`` (zelfde als migratie 0010).

Back-ups worden zonder rechten gedumpt (``--no-privileges``); na een herstel worden ze hier
opnieuw gezet. Row Level Security-policy's zelf zitten wel in de dump.
"""

from sqlalchemy import Connection, text

APP_ROLE = "financeos_app"

GRANT_STATEMENTS = (
    f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}",
    f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {APP_ROLE}",
    f"REVOKE INSERT, UPDATE, DELETE ON alembic_version, category_templates, rule_templates "
    f"FROM {APP_ROLE}",
    # Plannen (Sprint 12) enkel lezen; bestaat de tabel nog niet, dan slaat apply_grants dit over.
    f"REVOKE INSERT, UPDATE, DELETE ON plans FROM {APP_ROLE}",
    f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP_ROLE}",
    f"GRANT EXECUTE ON FUNCTION app_current_household() TO {APP_ROLE}",
    f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
    f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {APP_ROLE}",
    f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO {APP_ROLE}",
)


def has_tenancy(conn: Connection) -> bool:
    return bool(conn.scalar(text("SELECT 1 FROM pg_proc WHERE proname = 'app_current_household'")))


def apply_grants(conn: Connection) -> None:
    """Rechten van de app-rol zetten (idempotent); enkel als het schema al gezinnen kent."""
    if not has_tenancy(conn):
        return
    conn.execute(
        text(
            "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'financeos_app') "
            "THEN CREATE ROLE financeos_app NOLOGIN; END IF; END $$"
        )
    )
    conn.execute(text(f"GRANT {APP_ROLE} TO CURRENT_USER"))
    has_plans = conn.scalar(text("SELECT to_regclass('public.plans') IS NOT NULL"))
    for statement in GRANT_STATEMENTS:
        if " ON plans " in statement and not has_plans:
            continue
        conn.execute(text(statement))
