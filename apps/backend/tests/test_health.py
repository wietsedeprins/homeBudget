import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.db.session import get_session
from app.main import create_app
from tests.routes import api_routes


def test_liveness(anon_client: TestClient) -> None:
    response = anon_client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "financeos-backend"


def test_readiness_reports_unavailable_without_database() -> None:
    class BrokenSession:
        def execute(self, *_args, **_kwargs):
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    app = create_app()
    app.dependency_overrides[get_session] = lambda: BrokenSession()
    with TestClient(app) as c:
        response = c.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "database": "unavailable",
        "migration_revision": None,
    }


@pytest.mark.db
@pytest.mark.usefixtures("database")
def test_readiness_with_database(anon_client: TestClient, alembic_config: Config) -> None:
    head = ScriptDirectory.from_config(alembic_config).get_current_head()
    response = anon_client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "migration_revision": head}


def test_no_payment_or_transfer_routes() -> None:
    """Read-only principe: er mogen geen betaal- of overschrijvingsroutes bestaan."""
    paths = [r.path.lower() for r in api_routes(create_app())]
    assert len(paths) >= 40, "routes niet gevonden: de controle zou niets testen"
    forbidden = ("payment", "transfer", "betaling", "overschrijving", "pay")
    assert not [p for p in paths if any(word in p for word in forbidden)]


def test_security_headers_and_safe_error_logging(caplog: pytest.LogCaptureFixture) -> None:
    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app()

    @app.get("/boom-test")
    def boom() -> None:
        raise RuntimeError("DETAIL: Key (iban)=(BE68539007547034) bestaat al")

    with TestClient(app) as c:
        ok = c.get("/health")
        assert ok.headers["x-content-type-options"] == "nosniff"
        assert ok.headers["x-frame-options"] == "DENY"
        assert ok.headers["cache-control"] == "no-store"
        with caplog.at_level("ERROR"):
            r = c.get("/boom-test")
    assert r.status_code == 500 and r.json() == {"detail": "Interne fout."}
    assert r.headers["cache-control"] == "no-store"
    logged = caplog.text
    assert "RuntimeError" in logged and "/boom-test" in logged and "test_health.py" in logged
    assert "BE68" not in logged and "DETAIL" not in logged
