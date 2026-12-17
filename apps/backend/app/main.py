"""FastAPI-applicatie voor FinanceOS.

Alle bankfunctionaliteit is read-only: er bestaan geen endpoints voor betalingen of
overschrijvingen, en die worden ook niet toegevoegd.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api import banking, finance, health, imports
from app.core.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="FinanceOS API", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["*"],
    )
    app.include_router(health.router)
    app.include_router(imports.router)
    app.include_router(banking.router)
    app.include_router(finance.router)
    return app


app = create_app()
