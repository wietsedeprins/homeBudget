# CLAUDE.md – FinanceOS (homeBudget)

Richtlijnen voor Claude Code in deze repository. Lees dit vóór elke wijziging.

## Project

FinanceOS is een **lokaal persoonlijk financieel platform** voor KBC België-privérekeningen.
Het importeert transacties, categoriseert en analyseert ze. Claude is een assistent bovenop
gecontroleerde gegevens via een read-only MCP-server. **De database en de rekenlogica zijn de bron
van waarheid, niet Claude.**

Volledig ontwerp: `docs/design/KBC_FinanceOS_Technische_Architectuur_en_Ontwikkelplan.pdf`.
Samenvattingen: `docs/ARCHITECTURE.md`, `docs/DATABASE.md`, `docs/SECURITY.md`, `docs/API.md`.

## Vaste beslissingen (niet wijzigen zonder expliciete vraag van de gebruiker)

- Alleen privérekeningen; **uitsluitend read-only** (geen betalingen, overschrijvingen of bankwijzigingen).
- Eerste bankbron: **KBC CSV-export** (KBC Touch). Later eventueel PSD2 via een erkende AISP (bv. Salt Edge, nog te evalueren).
- Provider-onafhankelijk: elke bron is een **bank adapter** die naar één intern transactiemodel normaliseert.
- Stack:
  - Frontend: Next.js + TypeScript, grafieken met Recharts, tests met Vitest
  - Backend: Python + FastAPI, SQLAlchemy + Alembic, APScheduler, tests met Pytest
  - Database: PostgreSQL
  - MCP-server: TypeScript
  - Infrastructuur: Docker Compose
- Doelplatform: **macOS Apple Silicon** (arm64-compatibele images en dependencies).

## Repositorystructuur

```
apps/frontend/      Next.js-app (app/, components/, features/, lib/)
apps/backend/       FastAPI (api/, models/, schemas/, services/, imports/kbc/, analytics/, tests/)
apps/mcp-server/    TypeScript MCP-server (src/tools/, src/services/, tests/)
infrastructure/     docker/ en database/ (init-scripts e.d.)
data/imports/       Lokale CSV-imports – NOOIT committen
data/backups/       Lokale back-ups – NOOIT committen
docs/               Architectuur-, database-, security- en API-documentatie
scripts/            Hulpscripts (setup, backup, ...)
tests/              Integratie-/end-to-endtests over meerdere apps heen
```

## Harde regels

### Geld en berekeningen
- Bedragen altijd als **exacte decimalen**: `NUMERIC(14,2)` in PostgreSQL, `Decimal` in Python,
  string/decimal-bibliotheek in TypeScript. **Nooit float.**
- Totalen en aggregaties worden in SQL/Python berekend, nooit door het taalmodel.
- Valuta expliciet opslaan per transactie.

### Import en deduplicatie
- Deduplicatie: stabiele bankreferentie + `account_id`; anders een fingerprint
  (datum, bedrag, omschrijving, tegenpartij) met extra controle.
- Elke import wordt geregistreerd in `imports` (bestandsnaam, periode, aantallen, fouten).
- Herkomst (`source`) van elke transactie bewaren.
- CSV-parsing tolerant voor varianten (scheidingsteken, encoding, datumnotatie, decimaalkomma) maar
  **valideer strikt** en meld fouten; nooit stil gegevens laten vallen.

### Beveiliging
- **Nooit** KBC-inloggegevens vragen, opslaan of gebruiken; **geen browserautomatisatie** voor KBC.
- Secrets alleen via environment variables; `.env` staat in `.gitignore`. Alleen `.env.example` committen.
- Database niet publiek bereikbaar (poorten binden op `127.0.0.1`).
- MCP: **allowlist van read-only tools**, geen generieke SQL-tool, geen write-endpoints, geen API-proxy.
  De MCP-server praat met de backend-API, niet rechtstreeks met de database.
- Logging: geen volledige rekeningnummers (maskeer IBAN, bv. `BE** **** **** 1234`) en geen gevoelige transactiedetails.
- Dataminimalisatie richting AI: liever aggregaten; toon periode en datum van laatste import.

### Data
- Gebruik in tests en voorbeelden **alleen fictieve data**. Echte KBC-CSV's horen nooit in Git.
- Presenteer mockdata nooit als echte KBC-data.
- In de UI expliciet vermelden dat saldi "laatst geïmporteerd" zijn, niet live.

## Werkwijze

- Werk **sprint per sprint** (zie hieronder). Inspecteer eerst de repo, werk in kleine stappen,
  voer na elke module de relevante tests uit en los fouten op voor je verdergaat.
- Pin dependencies op actuele stabiele versies.
- Databasewijzigingen alleen via **Alembic-migraties**.
- Commit pas wanneer de tests van de stap slagen. Maak bestaande wijzigingen niet ongedaan.
- Rapporteer gewijzigde bestanden na elke stap.
- Documentatie in `docs/` bijwerken wanneer architectuur, schema, API of security verandert.

## Sprintplan

| Sprint | Inhoud | Klaar wanneer |
|---|---|---|
| 0 – Foundation | Structuur, Docker Compose, PostgreSQL, FastAPI, Next.js, Alembic, health checks, pytest/Vitest, docs | Compose start, DB bereikbaar, health checks OK, frontend bereikbaar, migraties werken, tests slagen |
| 1 – KBC Import | CSV-parser, validatie, normalisatie, accounts, deduplicatie, importgeschiedenis, foutafhandeling | KBC-transacties veilig geïmporteerd |
| 2 – Finance Engine | Categorisatie + regels, terugkerende betalingen, budgetten, maandberekeningen, spaardoelen | Betrouwbare rekenmotor |
| 3 – Dashboard | Overzicht, grafieken, transactielijst + filters, categoriebeheer, budgetweergave | Bruikbare webapp |
| 4 – Claude MCP | MCP-server, read-only tools, API-koppeling, `.mcp.json`, AI-rapporten | Claude kan analyseren |
| 5 – Automatisering & Security | Importdetectie, rapporten, meldingen, versleutelde back-ups, security review, integratietests | Eerste stabiele versie |

**Huidige status:** voorbereiding gedaan (structuur, docs, CLAUDE.md). Sprint 0 is nog niet gestart.

## Commando's

Worden ingevuld tijdens Sprint 0. Verwacht:

```bash
docker compose up -d --build
docker compose ps
# backend
cd apps/backend && pytest
# frontend
cd apps/frontend && npm test
```
