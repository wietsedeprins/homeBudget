"""FastAPI-applicatie voor FinanceOS.

Alle bankfunctionaliteit is read-only: er bestaan geen endpoints voor betalingen of
overschrijvingen, en die worden ook niet toegevoegd.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api import (
    account,
    auth,
    banking,
    billing,
    data_admin,
    finance,
    forecast,
    health,
    household,
    imports,
    mcp,
    opportunities,
    public,
    system,
    users,
)
from app.api.deps import require_user
from app.core.config import get_settings
from app.core.safe_logging import describe

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    # Financiële gegevens nooit laten cachen (browser, proxy).
    "Cache-Control": "no-store",
}
logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Start de geplande taken (enkel met FINANCEOS_SCHEDULER=true, dus niet in tests)."""
    scheduler = None
    if get_settings().financeos_scheduler:
        from app.scheduler import create_scheduler

        scheduler = create_scheduler()
        scheduler.start()
    yield
    if scheduler is not None:
        scheduler.shutdown(wait=False)


def create_app() -> FastAPI:
    settings = get_settings()
    # In productie (thuisserver) geen OpenAPI-pagina's: die zijn via de frontend-proxy bereikbaar.
    docs = settings.financeos_env != "production"
    app = FastAPI(
        title="FinanceOS API",
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
        allow_credentials=True,
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        """Securityheaders op elk antwoord, en onverwachte fouten zonder gegevens loggen.

        Zonder deze opvang logt de server de volledige foutboodschap, die bij databasefouten
        waarden uit verrichtingen kan bevatten.
        """
        try:
            response = await call_next(request)
        except Exception as exc:
            route = request.scope.get("route")
            path = getattr(route, "path", "?")
            logger.error("Onverwachte fout bij %s %s: %s", request.method, path, describe(exc))
            response = JSONResponse({"detail": "Interne fout."}, status_code=500)
        for key, value in SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        return response

    @app.middleware("http")
    async def reject_foreign_origins(request: Request, call_next):  # type: ignore[no-untyped-def]
        """CSRF-bescherming bovenop SameSite=Strict: wijzigende verzoeken met een vreemde
        ``Origin`` worden geweigerd. Verzoeken zonder ``Origin`` (curl, CLI) mogen."""
        origin = request.headers.get("origin")
        if (
            request.method in UNSAFE_METHODS
            and origin is not None
            and origin not in settings.cors_origins
        ):
            return JSONResponse({"detail": "Oorsprong niet toegestaan."}, status_code=403)
        return await call_next(request)

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(public.router)
    app.include_router(billing.webhooks)  # Mollie: zonder aanmelding, verifieert via de API
    protected = [Depends(require_user)]
    app.include_router(imports.router, dependencies=protected)
    app.include_router(banking.router, dependencies=protected)
    app.include_router(finance.router, dependencies=protected)
    app.include_router(opportunities.router, dependencies=protected)
    app.include_router(forecast.router, dependencies=protected)
    app.include_router(data_admin.router, dependencies=protected)
    app.include_router(household.router, dependencies=protected)
    app.include_router(users.router, dependencies=protected)
    app.include_router(account.router, dependencies=protected)
    app.include_router(billing.router, dependencies=protected)
    app.include_router(system.notifications_router, dependencies=protected)
    app.include_router(system.reports_router, dependencies=protected)
    app.include_router(system.system_router, dependencies=protected)
    # MCP: enkel GET en enkel met een API-token (zie app/api/mcp.py).
    app.include_router(mcp.router)
    return app


app = create_app()
