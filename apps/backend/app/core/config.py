"""Applicatieconfiguratie uit environment variables (nooit secrets hardcoden)."""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    financeos_env: str = "development"
    financeos_import_dir: str = "/data/imports"
    financeos_cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    # Sleutel voor HMAC van rekeningnummers (IBAN's worden nooit voluit opgeslagen).
    # Niet wijzigen na de eerste import: bestaande rekeningen worden dan niet meer herkend.
    financeos_secret_key: SecretStr = SecretStr("")
    financeos_max_upload_bytes: int = 10 * 1024 * 1024
    # Webinterface: sessieduur en of de sessiecookie enkel over HTTPS mag (achter een
    # TLS-proxy op true zetten; lokaal over http://127.0.0.1 moet dit false blijven).
    financeos_session_hours: int = 12
    financeos_cookie_secure: bool = False

    # Automatisering (Sprint 5). De scheduler draait enkel in de API-container
    # (FINANCEOS_SCHEDULER=true in docker compose), niet in tests of CLI-opdrachten.
    financeos_scheduler: bool = False
    financeos_timezone: str = "Europe/Brussels"
    financeos_auto_import: bool = True
    financeos_import_scan_minutes: int = 5
    financeos_stale_import_days: int = 14
    # Gezin van de beheerder van de installatie (Sprint 11): importmap, back-ups en
    # installatiemeldingen (back-up, sleutel) horen bij dit gezin.
    financeos_operator_household: int = 1
    # Back-ups: versleuteld met een wachtwoordzin (AES-256-GCM, sleutel via scrypt).
    # Zonder wachtwoordzin worden geen back-ups gemaakt (en verschijnt er een melding).
    financeos_backup_dir: str = "/data/backups"
    financeos_backup_passphrase: SecretStr = SecretStr("")
    financeos_backup_interval_hours: int = 24
    financeos_backup_keep: int = 14
    financeos_restore_test_days: int = 7
    # Map met pg_dump/pg_restore/psql (leeg = PATH); de versie moet bij de server passen.
    financeos_pg_bin_dir: str = ""

    # --- Sprint 12: publieke dienst --------------------------------------------------------
    # Publieke modus: registratie open, e-mailverificatie verplicht, tweestapsverificatie
    # verplicht voor beheerders. Uit (standaard) = eigen installatie zoals vroeger.
    financeos_public: bool = False
    # Basisadres voor links in e-mails en voor Mollie (bv. https://financeos.voorbeeld.be).
    financeos_public_url: str = "http://127.0.0.1:3000"
    # Vertrouw X-Forwarded-For / CF-Connecting-IP (enkel als de backend enkel via de
    # frontend-proxy bereikbaar is, zoals in docker compose).
    financeos_trust_forwarded: bool = False
    # Uitbater (juridische pagina's en e-mails).
    financeos_operator_name: str = ""
    financeos_contact_email: str = ""
    # E-mail: smtp | console (enkel ontwikkeling) | memory (tests) | none.
    financeos_mail_backend: str = "none"
    financeos_smtp_host: str = ""
    financeos_smtp_port: int = 587
    financeos_smtp_user: str = ""
    financeos_smtp_password: SecretStr = SecretStr("")
    financeos_smtp_starttls: bool = True
    financeos_mail_from: str = ""
    # Abonnementen (Mollie). Uit = geen limieten en geen betalingen.
    financeos_billing: bool = False
    financeos_mollie_api_key: SecretStr = SecretStr("")
    financeos_mollie_api_url: str = "https://api.mollie.com/v2"
    financeos_trial_days: int = 30
    financeos_grace_days: int = 7

    postgres_db: str = "financeos"
    postgres_user: str = "financeos"
    postgres_password: SecretStr = SecretStr("")
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    @property
    def database_url(self) -> URL:
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value() or None,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )

    @property
    def public_base_url(self) -> str:
        return self.financeos_public_url.rstrip("/")

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.financeos_cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
