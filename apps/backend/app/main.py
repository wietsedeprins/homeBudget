"""FastAPI-applicatie voor FinanceOS.

Alle bankfunctionaliteit is read-only: er bestaan geen endpoints voor betalingen of
overschrijvingen, en die worden ook niet toegevoegd.
"""

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api import auth, banking, finance, health, imports, mcp
from app.api.deps import require_user
from app.core.config import get_settings

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="FinanceOS API", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
        allow_credentials=True,
    )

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
    protected = [Depends(require_user)]
    app.include_router(imports.router, dependencies=protected)
    app.include_router(banking.router, dependencies=protected)
    app.include_router(finance.router, dependencies=protected)
    # MCP: enkel GET en enkel met een API-token (zie app/api/mcp.py).
    app.include_router(mcp.router)
    return app


app = create_app()
