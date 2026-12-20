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


def test_api_docs_hidden_in_production(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from fastapi.testclient import TestClient

    from app.core.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("FINANCEOS_ENV", "production")
    get_settings.cache_clear()
    try:
        with TestClient(create_app()) as client:
            assert client.get("/docs").status_code == 404
            assert client.get("/openapi.json").status_code == 404
            assert client.get("/health").status_code == 200
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
    with TestClient(create_app()) as client:
        assert client.get("/openapi.json").status_code == 200
