# homeBudget – FinanceOS

Lokaal persoonlijk financieel platform voor KBC België-privérekeningen. Het importeert
transacties uit KBC CSV-exports, categoriseert ze, beheert budgetten en spaardoelen en laat
Claude via een **read-only** MCP-server vragen beantwoorden over de gecontroleerde cijfers.

> Status: Sprint 0 (Foundation) afgerond: lokale omgeving, health checks, migraties en tests.

## Principes

- Uitsluitend lezen: geen betalingen of bankwijzigingen.
- Geen KBC-inloggegevens, geen browserautomatisatie.
- Database en rekenlogica zijn de bron van waarheid; Claude interpreteert.
- Bedragen als exacte decimalen.

## Stack

Next.js + TypeScript · Python + FastAPI · PostgreSQL · SQLAlchemy + Alembic ·
TypeScript MCP-server · Docker Compose · Pytest + Vitest

## Documentatie

- [Ontwerpdocument (PDF)](docs/design/KBC_FinanceOS_Technische_Architectuur_en_Ontwikkelplan.pdf)
- [Architectuur](docs/ARCHITECTURE.md)
- [Database](docs/DATABASE.md)
- [Security](docs/SECURITY.md)
- [API & MCP-tools](docs/API.md)
- [Richtlijnen voor Claude Code](CLAUDE.md)

## Starten (macOS Apple Silicon)

Vereisten: Docker Desktop. Voor lokaal ontwikkelen buiten Docker ook
[uv](https://docs.astral.sh/uv/) (Python 3.13) en Node.js 22.

```bash
cp .env.example .env        # kies een eigen POSTGRES_PASSWORD
docker compose up -d --build
docker compose ps           # alle services "healthy"
```

| Service | URL |
|---|---|
| Dashboard | http://127.0.0.1:3000 |
| API | http://127.0.0.1:8000 (OpenAPI: `/docs`) |
| Health | http://127.0.0.1:8000/health/ready |
| PostgreSQL | 127.0.0.1:5432 |

Migraties draaien automatisch bij het starten van de backend.

## Tests

```bash
cd apps/backend && uv sync && cd ../frontend && npm ci && cd ../..
./scripts/test.sh
```

Stoppen: `docker compose down` (data blijft bewaard in het volume `db-data`;
`docker compose down -v` wist ook de database).

![Dashboard na Sprint 0](docs/screenshots/sprint0-dashboard.png)
