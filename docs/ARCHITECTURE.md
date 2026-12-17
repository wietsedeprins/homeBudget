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
