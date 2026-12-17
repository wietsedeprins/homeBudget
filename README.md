# homeBudget – FinanceOS

Lokaal persoonlijk financieel platform voor KBC België-privérekeningen. Het importeert
transacties uit KBC CSV-exports, categoriseert ze, beheert budgetten en spaardoelen en laat
Claude via een **read-only** MCP-server vragen beantwoorden over de gecontroleerde cijfers.

> Status: Sprint 4 (Claude MCP) afgerond: Claude kan via een read-only MCP-server saldi,
> verrichtingen, maandoverzichten, budgetten, abonnementen, spaardoelen en inzichten opvragen
> en een maandrapport schrijven, bovenop de webinterface (Sprint 3), de rekenmotor (Sprint 2)
> en de KBC-import (Sprint 1).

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
cp .env.example .env        # kies POSTGRES_PASSWORD; FINANCEOS_SECRET_KEY: openssl rand -hex 32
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

**Eerste keer aanmelden:** open http://127.0.0.1:3000 en maak een lokaal FinanceOS-account aan
(gebruikersnaam + wachtwoord van minstens 12 tekens; dit is niet je KBC-login). Wachtwoord
vergeten of een gebruiker aanmaken vanaf de terminal:

```bash
docker compose exec backend python -m app.cli set-password <gebruikersnaam>
```

## KBC-verrichtingen importeren

1. Exporteer je verrichtingen in KBC Touch als CSV.
2. Open http://127.0.0.1:3000/import en kies het bestand, **of** plaats het in `data/imports/` en voer uit:
   `docker compose exec backend python -m app.cli import /data/imports/<bestand>.csv`

Een bestand dat een of meer ongeldige rijen bevat, wordt volledig geweigerd (niets opgeslagen) met
een foutmelding per rij. Overlappende exports opnieuw importeren is veilig: dubbele verrichtingen
worden overgeslagen. Saldi zijn de laatst geïmporteerde, geen live KBC-saldi.

Na elke import worden verrichtingen automatisch gecategoriseerd en terugkerende betalingen
herkend. Opnieuw berekenen (bv. na een upgrade) gebeurt ook bij het starten van de backend, of manueel:
`docker compose exec backend python -m app.cli process`

## Claude koppelen (MCP)

Vereist Node.js 22 op de Mac en een draaiende stack (`docker compose up -d`).

```bash
./scripts/mcp-setup.sh      # bouwt apps/mcp-server, maakt API-token 'claude' → ~/.financeos/mcp-token
claude                      # in deze map: keur de server 'financeos' uit .mcp.json goed
```

Vraag daarna bv. "Maak het maandrapport van vorige maand" of "Waar ging mijn geld naartoe dit
kwartaal?". Claude kan enkel lezen, ziet geen volledige rekeningnummers of mededelingen, en de
cijfers komen altijd uit FinanceOS. Claude Desktop en tokenbeheer: zie [docs/API.md](docs/API.md).

## Tests

```bash
cd apps/backend && uv sync && cd ../frontend && npm ci && cd ../mcp-server && npm ci && cd ../..
./scripts/test.sh
```

Stoppen: `docker compose down` (data blijft bewaard in het volume `db-data`;
`docker compose down -v` wist ook de database).

Screenshots met **fictieve** testdata:

![Overzicht](docs/screenshots/sprint3-overzicht.png)
![Transacties](docs/screenshots/sprint3-transacties.png)
![Budgetten](docs/screenshots/sprint3-budgetten.png)
![Import](docs/screenshots/sprint1-import.png)
