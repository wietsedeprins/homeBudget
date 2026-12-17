from app.core.config import Settings


def test_database_url_hides_password_in_repr() -> None:
    settings = Settings(postgres_password="geheim", postgres_host="db", postgres_db="x")
    assert "geheim" not in repr(settings)
    assert "geheim" not in str(settings.database_url)
    assert settings.database_url.drivername == "postgresql+psycopg"
    assert settings.database_url.host == "db"


def test_cors_origins_parsing() -> None:
    settings = Settings(financeos_cors_origins="http://a, http://b ,")
    assert settings.cors_origins == ["http://a", "http://b"]
