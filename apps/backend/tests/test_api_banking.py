"""API-tests voor import, rekeningen en transacties. Alle data is fictief."""

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import get_settings

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("clean_db")]


def upload(client: TestClient, data: bytes, name: str = "kbc.csv"):
    return client.post("/imports", files={"file": (name, data, "text/csv")})


def test_upload_and_list(client: TestClient, kbc_basis: bytes) -> None:
    response = upload(client, kbc_basis)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "completed"
    assert body["rows_imported"] == 5

    history = client.get("/imports").json()
    assert [h["id"] for h in history] == [body["id"]]
    assert client.get(f"/imports/{body['id']}").json()["filename"] == "kbc.csv"
    assert client.get("/imports/999").status_code == 404


def test_failed_upload_is_recorded(client: TestClient) -> None:
    response = upload(client, b"foo;bar\n1;2\n")
    assert response.status_code == 201
    assert response.json()["status"] == "failed"
    assert client.get("/imports").json()[0]["status"] == "failed"


def test_accounts_amounts_are_strings(client: TestClient, kbc_basis: bytes) -> None:
    upload(client, kbc_basis)
    (account,) = client.get("/accounts").json()
    assert account["last_balance"] == "2519.55"
    assert account["iban_masked"] == "BE** **** **** 7034"
    assert account["provider"] == "kbc_csv"


def test_transactions_filters_and_pagination(client: TestClient, kbc_basis: bytes) -> None:
    upload(client, kbc_basis)
    page = client.get("/transactions", params={"limit": 2}).json()
    assert page["total"] == 5
    assert len(page["items"]) == 2
    assert page["items"][0]["booking_date"] == "2026-12-02"
    assert page["items"][0]["amount"] == "-123.45"
    assert "counterparty_iban_hmac" not in page["items"][0]

    december = client.get("/transactions", params={"date_from": "2026-12-01"}).json()
    assert december["total"] == 3

    search = client.get("/transactions", params={"q": "loon"}).json()
    assert search["total"] == 1
    assert search["items"][0]["counterparty_iban_masked"] == "BE** **** **** 7061"

    assert client.get("/transactions", params={"q": "%"}).json()["total"] == 0
    assert client.get("/transactions", params={"limit": 1000}).status_code == 422


def test_rejects_wrong_extension(client: TestClient, kbc_basis: bytes) -> None:
    assert upload(client, kbc_basis, name="kbc.xlsx").status_code == 400


def test_rejects_too_large_file(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "financeos_max_upload_bytes", 10)
    assert upload(client, b"x" * 11).status_code == 413


def test_missing_secret_key(
    client: TestClient, kbc_basis: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "financeos_secret_key", SecretStr(""))
    response = upload(client, kbc_basis)
    assert response.status_code == 503
    assert "FINANCEOS_SECRET_KEY" in response.json()["detail"]
    assert client.get("/transactions").json()["total"] == 0
