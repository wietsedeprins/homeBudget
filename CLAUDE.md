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
- Doelplatform: **macOS Apple Silicon** (arm64-compatibele images en dependencies), plus een
  Linux-VM (Proxmox) voor productie en test (`docs/DEPLOY.md`).
- Op vraag van de gebruiker (dec 2026) evolueert FinanceOS naar een **dienst voor meerdere
  gezinnen met abonnement** (Sprint 11–12, `docs/ROADMAP.md`). Sinds Sprint 11 kan een
  installatie meerdere gezinnen bevatten (gescheiden met Row Level Security); de
  Mac-installatie met eigen gegevens (gezin 1) blijft ondersteund.

## Repositorystructuur

```
apps/frontend/      Next.js-app (app/, components/, features/, lib/)
apps/backend/       FastAPI; Python-package `app/` met api/, core/, db/, models/, schemas/,
                    services/, imports/kbc/, analytics/; tests in tests/; migraties in alembic/
apps/mcp-server/    TypeScript MCP-server (src/tools/, src/services/, tests/)
infrastructure/     docker/<service>/Dockerfile en database/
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
| 6 – Besparingen & rekeningen | Besparingskansen met onderbouwing, rekeningbeheer (soort, verbergen), filter per rekening | Versie 1.1 |
| 7 – Cashflowvoorspelling | Verwacht saldo 30/60/90 dagen, drempel per rekening, waarschuwingen, MCP-tool | Versie 1.2 |
| 8 – Gegevensbeheer & gezin | Import ongedaan maken, rekening verwijderen, alles wissen, export; gezinsleden, analyse per persoon, verdeling gezamenlijke kosten, kosten per categorie, MCP-tool | Versie 1.3 |
| 9 – Thuisserver | Proxmox-VM achter Nginx Proxy Manager (HTTPS), enkel LAN/Tailscale, Secure-cookie, MCP via HTTPS, back-ups naar NAS, `docs/DEPLOY.md` | Versie 1.4 |
| 10 – Omgevingen | Productie + test op dezelfde VM (aparte kloon/project/database), fictieve demodata + banner, `update.sh` (test → productie → Mac) | Versie 1.5 |
| 11 – Meerdere gezinnen | Gezinnen als tenant, gebruikers met rollen, uitnodigingen, privé/gedeelde rekeningen, RLS, migratie naar gezin 1 | Versie 1.6 – isolatietests over alle routes |
| 12 – Publieke dienst | Plannen (Proef/Basis/Plus), Mollie, registratie + e-mailverificatie, wachtwoordherstel, 2FA (TOTP), alleen-lezen na respijt, rate limiting per IP, Cloudflare Tunnel, juridische sjablonen | Versie 1.7 |

**Huidige status:** Sprint 12 afgerond – versie 1.7 (`docs/ROADMAP.md`). Nieuwe wensen als losse verbeteringen of een volgende sprint
(kandidaten uit het ontwerp, versie 2: extra banken, Open Banking).

## Commando's

```bash
./scripts/setup.sh                   # .env aanmaken/aanvullen (sterke secrets) + stack starten
./scripts/setup.sh --server <LAN-IP> # idem op een thuisserver (zie docs/DEPLOY.md)
./scripts/setup.sh --server <LAN-IP> --test   # testomgeving (aparte kloon, demodata)
./scripts/update.sh [ref]            # back-up + code ophalen + herbouwen (test → prod → Mac)
docker compose exec backend python -m app.cli seed-demo   # fictieve demodata (niet in productie)
docker compose up -d --build         # db (5432), backend (8000), frontend (3000), alles op 127.0.0.1
docker compose ps
./scripts/test.sh                    # ruff + pytest + tsc + vitest + MCP (vereist draaiende db)
./scripts/integration-test.sh        # aparte Compose-stack (financeos-it), end-to-end
docker compose exec backend python -m app.cli backup | restore-test | maintenance | report 2026-11
docker compose exec backend python -m app.cli import /data/imports/<bestand>.csv

# Backend lokaal (uv)
cd apps/backend && uv sync
uv run pytest                        # db-tests gebruiken automatisch database <POSTGRES_DB>_test
uv run alembic revision --autogenerate -m "beschrijving"   # nieuwe migratie
uv run alembic upgrade head

# MCP-server (Claude)
./scripts/mcp-setup.sh               # bouwt apps/mcp-server + token in ~/.financeos/mcp-token
./scripts/mcp-setup.sh --remote https://<adres> <gebruiker>@<server>   # Claude ↔ thuisserver

# Gezinnen (Sprint 11); zonder --household werkt elke CLI-opdracht op gezin 1
docker compose exec -it backend python -m app.cli create-household "<naam>" <beheerder>
docker compose exec backend python -m app.cli list-households
docker compose exec backend python -m app.cli --household 2 create-token claude --user <naam>

# Frontend lokaal
cd apps/frontend && npm ci
npm run dev | npm test | npm run typecheck | npm run build
```

## Conventies

- Backend: Python 3.13, dependencies exact gepind in `pyproject.toml` + `uv.lock`; lint/format met ruff.
- Frontend: Node 22, exacte versies in `package.json` + `package-lock.json`; TypeScript strict.
- Health: `GET /health` (liveness), `GET /health/ready` (database + migratierevisie), frontend `GET /api/health`.
- Nieuwe modellen importeren in `app/models/__init__.py` zodat Alembic ze ziet; gebruik `Money` uit `app/models/base.py` voor bedragen.
- Tests die PostgreSQL nodig hebben krijgen `@pytest.mark.db` en de fixture `database`.
- UI-teksten in het Nederlands (nl-BE).
- Nieuwe bankbron: implementeer `BankAdapter` (`app/imports/base.py`) en registreer in `app/imports/__init__.py`.
- Imports zijn alles-of-niets; fout-/waarschuwingsberichten bevatten nooit celwaarden, bedragen of IBAN's.
- Volledige IBAN's alleen in geheugen tijdens parsing; opslag via `iban_hmac()` + `mask_iban()`.
- Frontend: bedragen komen als decimale strings uit de API; rekenen/formatteren met `lib/money.ts` (BigInt), nooit `Number()`/`parseFloat`.
- Fictieve testbestanden staan in `apps/backend/tests/fixtures/kbc/`; synthetische CSV's in tests via `tests/kbc_builder.py`.
- Rekenmotor in `app/analytics/`; na wijzigingen aan regels/categorieën `process_all()` aanroepen.
  Manuele categorieën (`category_source='manual'`) nooit automatisch overschrijven.
- Nieuwe systeemcategorieën/-regels alleen via een Alembic-migratie.
- Authenticatie: nieuwe routers met data krijgen `dependencies=[Depends(require_user)]` in `app/main.py`
  (`test_all_data_routes_require_login` bewaakt dit). In tests is `client` aangemeld, `anon_client` niet.
- Frontend praat met de backend via `/api/backend/*` (`lib/proxy.ts`), nooit rechtstreeks met poort 8000.
  Grafieken: `toChartValue()` enkel voor afmetingen; tonen altijd met `formatAmount()`.
- Pagina's in `features/<naam>/`, met een injecteerbare `api`-prop voor tests en fictieve data uit `tests/fixtures.ts`.
- Route-bewakingstests gebruiken `tests/routes.py` (`api_routes()`); `app.routes` toont ingesloten
  routers in FastAPI 0.168 niet meer als losse routes.
- MCP: de backend-router `/mcp` is uitsluitend `GET` met `require_mcp_token` en geeft geminimaliseerde
  data + `meta`. Een nieuwe tool = endpoint in `app/api/mcp.py` + entry in de allowlist
  `apps/mcp-server/src/tools/definitions.ts` (+ `ALLOWED_PATHS` in `src/services/api.ts`) + tests.
- MCP-server: `cd apps/mcp-server && npm ci && npm test && npm run build`; logt enkel naar stderr.
- Achtergrondtaken: `app/scheduler.py` (enkel met `FINANCEOS_SCHEDULER=true`, dus niet in tests/CLI).
  Elke taak via `run_job()` (`app/services/jobs.py`) → `job_runs`; foutteksten via `JobError`,
  zonder gegevens. Planning met inhaalcontroles (laatste geslaagde run), geen vaste kloktijden.
- Meldingen: `notify()` met een stabiele `dedup_key` en een Nederlandse frontendlink
  (`/budgetten`, `/systeem`, ...); nooit IBAN's of individuele verrichtingen in titel/tekst.
- Onverwachte fouten loggen met `safe_logging.describe(exc)`, nooit `logger.exception` of `str(exc)`.
- Back-ups enkel via `app/services/backup.py`; herstellen enkel via de CLI, nooit via de API.
  `pg_dump`/`pg_restore` via `FINANCEOS_PG_BIN_DIR` (lokaal: `scripts/pgtools`, via de db-container).
- Integratietests in `tests/integration/` (stdlib-HTTP via de frontend-proxy), fictieve data.
- Rekeningkeuze: analysefuncties nemen een `AccountScope` (`app/analytics/scope.py`, standaard
  alle niet-verborgen rekeningen); API via `ScopeDep` (`app/api/scope.py`). Nieuwe analyses en
  MCP-endpoints filteren altijd op een scope zodat verborgen rekeningen buiten blijven.
- Besparingskansen in `app/analytics/opportunities.py`: elke kans heeft een stabiele `key`, een
  uitleg en `evidence` met de cijfers; bedragen enkel in Python berekend, nooit "geschat".
- Cashflowvoorspelling in `app/analytics/forecast.py`: vertrekpunt = laatst geïmporteerd saldo,
  dan terugkerende reeksen + gemiddelde variabele uitgaven; rekeningen zonder saldo komen in
  `skipped` met reden. Rekeningen in teksten/meldingen/MCP enkel via `account_label()`
  (naam of `rekening …1234`).
- Gegevensbeheer enkel via `app/services/data_admin.py`: verwijderen in één transactie, audit met
  aantallen, daarna `process_all()`. Destructieve acties (rekening, alles) vragen het wachtwoord
  opnieuw. Exports via `export_csv()` (gemaskeerd, formule-injectiebescherming).
- Gezinsanalyse in `app/analytics/household.py` (groepen als `AccountScope`); bedragen komen uit
  `monthly_summary()`. Rekeningnummers van gezinsleden enkel als `iban_hmac` + `iban_masked`.
- Thuisserver (`docs/DEPLOY.md`): enkel de frontend mag buiten 127.0.0.1 luisteren
  (`FINANCEOS_FRONTEND_BIND`); db en backend nooit. De proxy geeft `Authorization` enkel door
  voor `GET mcp/*` (`Bearer fos_…`), nergens anders. `FINANCEOS_ENV=production` = geen `/docs`.
  De MCP-server leest de API-URL uit `FINANCEOS_API_URL` of `~/.financeos/api-url`.
- Omgevingen: `FINANCEOS_ENV` = `development` | `test` | `production` (zichtbaar in `GET /health`).
  Test = aparte kloon met `COMPOSE_PROJECT_NAME=financeos-test`; demodata enkel via
  `app/services/demo.py` (geweigerd in productie en in een niet-lege database), altijd als
  "DEMO … (fictief)" gelabeld; de frontend toont dan `EnvironmentBanner`.
- Frontend-proxy: padsegmenten zonder punt (`/data/export/transactions`, niet `….csv`); de
  bestandsnaam komt uit `Content-Disposition`.
- Gezinnen (Sprint 11): elke gegevenstabel heeft `household_id` via `TenantMixin`
  (`app/models/base.py`), met als standaardwaarde het gezin van de sessie. Vul het nooit zelf
  in. PostgreSQL RLS (rol `financeos_app`) scheidt de gezinnen.
  - Een nieuwe gegevenstabel krijgt in haar migratie `household_id`, ENABLE + FORCE RLS, de
    policy `tenant_isolation` (zie 0010); `test_every_tenant_table_has_forced_rls` bewaakt dit.
    Voeg de tabel ook toe aan `clean_db`.
  - Unieke sleutels gelden altijd per gezin: `(household_id, …)`. `ON CONFLICT` gebruikt
    dezelfde kolommen.
  - Sessies buiten een verzoek: `household_session(id)` (`app/db/session.py`). Een sessie zonder
    gezin ziet niets.
  - Privé-rekeningen worden in ORM-queries automatisch gefilterd (`app/db/tenant.py`).
    Aggregaten over het hele gezin, import en beheeracties gebruiken `all_accounts()` of
    `@household_wide`, en geven nooit details van privé-rekeningen terug.
  - Geen ruwe `text()`-SQL op gegevens in de app. Beheeracties krijgen `AdminUser`
    (`require_admin`).
  - Uitzondering: `subscriptions`/`billing_events` hebben RLS; de Mollie-webhook zet eerst het
    gezin uit de bij Mollie opgevraagde betaling. `plans` is enkel leesbaar voor de app-rol.
  - Tests: `client` is beheerder van gezin 1. Andere gebruikers maak je met
    `as_user(household_id=…, role=…, member_id=…)` (`tests/conftest.py`), MCP-tokens met
    `mcp_token()`. `tests/test_tenancy.py` bewaakt de isolatie over alle routes.
- Publieke dienst (Sprint 12): alles achter `FINANCEOS_PUBLIC` en `FINANCEOS_BILLING`
  (standaard uit; Mac en test blijven zoals ze zijn). Het gezin van de uitbater betaalt nooit.
  - Eenmalige tokens enkel via `app/services/auth_tokens.py` (hash, vervaldatum, één keer).
    Mails via `app/services/mailer.py` (`memory` in tests: `OUTBOX`); nooit financiële gegevens
    of wachtwoorden in mails. Antwoorden op registratie/herstel verraden niet of een adres bestaat.
  - TOTP in `app/core/totp.py` (geheim versleuteld, herstelcodes als hash, `totp_last_step`
    tegen hergebruik). `require_admin` weigert beheerders zonder 2FA in de publieke modus.
  - Abonnementen in `app/services/billing.py`; Mollie enkel via `app/services/mollie.py`
    (stdlib, tests: `set_mollie(FakeMollie)`). Webhooks nooit vertrouwen: betaling opvragen.
    Alleen-lezen (402) zit in `require_user` voor niet-GET; `/billing`, `/account`, `/data/`
    en `/notifications` blijven toegestaan. Bedragen als `Decimal`.
  - Publieke auth-routes krijgen `dependencies=Limited` (rate limit per IP, `app/core/ratelimit.py`).
    Nieuwe publieke pagina's in de frontend toevoegen aan `PUBLIC_PATHS` in `AuthGate`.
  - Facturatiepagina is `/plan` ("Plan en betaling"); `/abonnementen` = terugkerende betalingen.
