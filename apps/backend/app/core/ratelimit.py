"""Rate limiting per IP-adres (in het geheugen, één backendproces) voor de publieke routes:
aanmelden, registreren, wachtwoord vergeten, uitnodigingen en tweestapsverificatie.

Achter de frontend-proxy (en Cloudflare/NPM) ziet de backend enkel het adres van de proxy;
met ``FINANCEOS_TRUST_FORWARDED=true`` gebruikt hij ``CF-Connecting-IP`` of het laatste
adres in ``X-Forwarded-For`` (toegevoegd door de dichtstbijzijnde proxy).
"""

import threading
import time
from collections import deque

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


def client_ip(request: Request) -> str:
    if get_settings().financeos_trust_forwarded:
        cf = request.headers.get("cf-connecting-ip")
        if cf:
            return cf.strip()
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "onbekend"


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float) -> None:
        self.limit = limit
        self.window = window_seconds
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def hit(self, key: str) -> bool:
        """Registreert een poging; False als de limiet bereikt is."""
        now = time.monotonic()
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] > self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            if len(self._hits) > 10_000:  # geheugen begrenzen
                self._hits = {k: v for k, v in self._hits.items() if v}
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


# 30 gevoelige verzoeken per IP per 10 minuten (aanmelden, registreren, herstel, 2FA).
auth_limiter = RateLimiter(limit=30, window_seconds=600)


def limit_auth(request: Request) -> None:
    """FastAPI-dependency voor publieke authenticatieroutes.

    Enkel actief in de publieke modus of achter een vertrouwde proxy: zonder doorgegeven
    IP-adres komen alle verzoeken van de frontend-container en zou de limiet voor het hele
    gezin samen gelden. Lokaal beschermt de vertraging per gebruikersnaam (``throttle``).
    """
    settings = get_settings()
    if not (settings.financeos_public or settings.financeos_trust_forwarded):
        return
    if not auth_limiter.hit(client_ip(request)):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Te veel pogingen vanaf dit adres. Probeer het over enkele minuten opnieuw.",
        )
