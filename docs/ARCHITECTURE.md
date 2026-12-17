# Architectuur

## Componenten

| Onderdeel | Technologie | Rol |
|---|---|---|
| Frontend | Next.js + TypeScript, Recharts | Dashboard, transacties, budgetten, instellingen |
| Backend API | Python + FastAPI | Validatie, businesslogica, API |
| Database | PostgreSQL | Transacties, rekeningen, budgetten, audit |
| ORM / migraties | SQLAlchemy + Alembic | Modellen en schemawijzigingen |
| Import | Python CSV-parser | KBC-bestanden inlezen en normaliseren |
| Jobs | APScheduler | Geplande taken en rapporten |
| AI-integratie | MCP-server in TypeScript | Read-only tools voor Claude |
| Containers | Docker Compose | Reproduceerbare lokale omgeving |
| Tests | Pytest + Vitest | Backend- en frontendtests |

## Gegevensstroom

```
KBC CSV / (later) PSD2-provider
            |
     FinanceOS Backend
  +---------+-----------+
  |         |           |
CSV Import  Bank Adapter  Finance Engine
  |         |           |
  +---------+-----------+
            |
        PostgreSQL
         /       \
   Next.js UI   MCP Server
                    |
                  Claude
```

## Provider-onafhankelijk ontwerp

Elke bron (KBC CSV, later Open Banking, andere banken) implementeert een `BankAdapter`-interface
die ruwe data omzet naar één intern transactiemodel. De rest van de applicatie kent alleen dat model.

## Ontwerpprincipe

Claude krijgt geen rechtstreekse databaseverbinding. De MCP-server roept uitsluitend vooraf
gedefinieerde, read-only backendendpoints aan. Totalen worden door SQL/Python berekend.

## Integratiefasen

- **Fase A – CSV-import (v1):** download uit KBC Touch → upload/importmap → validatie → normalisatie → deduplicatie → importgeschiedenis.
- **Fase B – Open Banking (v2):** via erkende AISP, pas na verificatie van KBC-dekking, consentduur, prijs en voorwaarden.

## Implementatie (Sprint 0)

```
docker-compose.yml
├── db        postgres:17-alpine, volume db-data, 127.0.0.1:5432
├── backend   infrastructure/docker/backend/Dockerfile  (python:3.13-slim + uv)
│             start: alembic upgrade head → uvicorn app.main:app, 127.0.0.1:8000
└── frontend  infrastructure/docker/frontend/Dockerfile (node:22-alpine, Next.js standalone)
              127.0.0.1:3000
```

Backend-package `apps/backend/app/`:

| Map | Inhoud |
|---|---|
| `api/` | FastAPI-routers (nu: `health`) |
| `core/` | Configuratie (`config.py`), maskering van IBAN's (`masking.py`) |
| `db/` | Engine en sessies |
| `models/` | SQLAlchemy-modellen; `base.py` met naming conventions en `Money`-type |
| `schemas/` | Pydantic-schema's voor API-responses |
| `services/` | Businesslogica (vanaf Sprint 1) |
| `imports/kbc/` | KBC CSV-adapter (Sprint 1) |
| `analytics/` | Rekenmotor (Sprint 2) |

Frontend `apps/frontend/`: Next.js App Router (`app/`), componenten in `components/`,
API-client en navigatie in `lib/`, feature-modules in `features/` (vanaf Sprint 1).
