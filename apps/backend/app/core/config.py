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
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.financeos_cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
