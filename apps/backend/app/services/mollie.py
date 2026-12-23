"""Minimale Mollie-client (API v2) met de standaardbibliotheek.

FinanceOS ziet nooit kaart- of rekeninggegevens van de betaling: de klant betaalt op de
afrekenpagina van Mollie. Mollie-webhooks zijn niet ondertekend; daarom wordt elke betaling
na een webhook opnieuw opgevraagd bij Mollie met de API-sleutel (aanbevolen werkwijze).
"""

import json
import urllib.error
import urllib.request
from decimal import Decimal
from typing import Any

from app.core.config import get_settings


class MollieError(RuntimeError):
    """Fout van Mollie; de boodschap bevat geen gegevens van de klant."""


def _amount(value: Decimal, currency: str) -> dict[str, str]:
    return {"currency": currency, "value": f"{value:.2f}"}


class MollieClient:
    def __init__(self, api_key: str, base_url: str) -> None:
        if not api_key:
            raise MollieError("FINANCEOS_MOLLIE_API_KEY ontbreekt.")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(  # noqa: S310 – vaste https-URL uit de configuratie
            f"{self.base_url}{path}", data=data, method=method
        )
        req.add_header("Authorization", f"Bearer {self.api_key}")
        req.add_header("Accept", "application/json")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=20) as res:  # noqa: S310
                raw = res.read()
        except urllib.error.HTTPError as exc:
            raise MollieError(f"Mollie antwoordde met status {exc.code}.") from exc
        except OSError as exc:
            raise MollieError("Mollie is niet bereikbaar.") from exc
        return json.loads(raw) if raw else None

    def create_customer(self, name: str, email: str | None) -> dict[str, Any]:
        body: dict[str, Any] = {"name": name}
        if email:
            body["email"] = email
        return self._request("POST", "/customers", body)

    def create_first_payment(
        self,
        customer_id: str,
        amount: Decimal,
        currency: str,
        description: str,
        redirect_url: str,
        webhook_url: str,
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/payments",
            {
                "amount": _amount(amount, currency),
                "customerId": customer_id,
                "sequenceType": "first",
                "description": description,
                "redirectUrl": redirect_url,
                "webhookUrl": webhook_url,
                "metadata": metadata,
            },
        )

    def get_payment(self, payment_id: str) -> dict[str, Any]:
        return self._request("GET", f"/payments/{payment_id}")

    def create_subscription(
        self,
        customer_id: str,
        amount: Decimal,
        currency: str,
        description: str,
        start_date: str,
        webhook_url: str,
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/customers/{customer_id}/subscriptions",
            {
                "amount": _amount(amount, currency),
                "interval": "1 month",
                "description": description,
                "startDate": start_date,
                "webhookUrl": webhook_url,
                "metadata": metadata,
            },
        )

    def update_subscription(
        self,
        customer_id: str,
        subscription_id: str,
        amount: Decimal,
        currency: str,
        description: str,
    ) -> dict[str, Any]:
        return self._request(
            "PATCH",
            f"/customers/{customer_id}/subscriptions/{subscription_id}",
            {"amount": _amount(amount, currency), "description": description},
        )

    def cancel_subscription(self, customer_id: str, subscription_id: str) -> None:
        self._request("DELETE", f"/customers/{customer_id}/subscriptions/{subscription_id}")


_override: MollieClient | None = None


def get_mollie() -> MollieClient:
    """Client met de sleutel uit de configuratie (tests vervangen hem via ``set_mollie``)."""
    if _override is not None:
        return _override
    settings = get_settings()
    return MollieClient(
        settings.financeos_mollie_api_key.get_secret_value(), settings.financeos_mollie_api_url
    )


def set_mollie(client: MollieClient | None) -> None:
    global _override  # noqa: PLW0603 – enkel voor tests
    _override = client
