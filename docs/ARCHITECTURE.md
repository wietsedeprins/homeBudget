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

## Webinterface (Sprint 3)

```
Browser ──(zelfde oorsprong, cookie HttpOnly/SameSite=Strict)──> Next.js :3000
   /api/backend/<pad>  ── route handler (lib/proxy.ts) ──> FINANCEOS_BACKEND_URL (backend:8000)
```

- `components/AuthGate.tsx` toont eerst het aanmaak- of aanmeldscherm (`/auth/status`); een `401`
  van eender welk verzoek toont opnieuw de login.
- Pagina's: Overzicht (kaarten, grafiek inkomsten/uitgaven, uitgaven per categorie, budgetten,
  terugkerende betalingen, recente verrichtingen, spaardoelen), Transacties (filters, paginering,
  categorie wijzigen met optionele regel), Budgetten (per maand), Abonnementen (bevestigen/negeren),
  Spaardoelen, Categorieën en regels, Import.
- Bedragen blijven decimale strings; rekenen/formatteren via `lib/money.ts` (BigInt). Enkel voor
  grafiekafmetingen zet `toChartValue()` om naar een getal; labels gebruiken de originele string.

Backend-package `apps/backend/app/`:

| Map | Inhoud |
|---|---|
| `api/` | FastAPI-routers: `health`, `imports`, `banking`, `finance`, `auth`, `mcp` (read-only, API-token) |
| `core/` | Configuratie, IBAN-maskering (`masking.py`), IBAN-HMAC (`identifiers.py`) |
| `db/` | Engine en sessies |
| `models/` | SQLAlchemy-modellen; `base.py` met naming conventions en `Money`-type |
| `schemas/` | Pydantic-schema's voor API-responses |
| `services/` | `importer.py` (validatie → dedup → opslag → registratie), `accounts.py` |
| `imports/` | `base.py` (`BankAdapter`, `NormalizedTransaction`), `kbc/` (CSV-adapter en parsing) |
| `analytics/` | Rekenmotor (Sprint 2), inzichten (`insights.py`, Sprint 4) |

Frontend `apps/frontend/`: Next.js App Router (`app/`), componenten in `components/`,
API-client, geldformattering (`money.ts`, BigInt-centen) en navigatie in `lib/`,
feature-modules in `features/` (`imports/`, `overview/`).

## Importstroom (Sprint 1)

```
Upload (UI /import of POST /imports) of CLI (python -m app.cli import <bestand>)
  → BankAdapter.parse()     decoderen (UTF-8/cp1252/UTF-16), regeleinden (LF/CRLF/CR), scheidingsteken, kolommen herkennen (ook naamloze kolommen achteraan), losse puntkomma in tekst herstellen,
                            elke rij strikt valideren, saldo-controle (waarschuwing)
  → bij ≥1 fout: import 'failed' geregistreerd, niets opgeslagen
  → importer: rekeningen (HMAC), fingerprints, INSERT … ON CONFLICT DO NOTHING
  → import 'completed' met periode en tellingen + audit-log, in één transactie
```

Een nieuwe bron toevoegen = een klasse met `provider`, `display_name` en `parse(bytes) -> ParseResult`
registreren in `app/imports/__init__.py`. De rest van de applicatie blijft ongewijzigd.

## Finance Engine (Sprint 2)

`app/analytics/` bevat de rekenmotor; alle bedragen zijn `Decimal`, aggregaties gebeuren in SQL.

```
process_all()  (na elke import met nieuwe rijen, bij containerstart via `python -m app.cli process`,
                na wijzigingen aan regels/categorieën, of via POST /categorize)
  → categorization.categorize()   manuele categorie blijft altijd; eigen rekening als tegenpartij
                                   → 'Interne overschrijving'; anders eerste actieve regel
                                   (priority aflopend, dan id)
  → recurring.detect_recurring()   groepeert per rekening + handelaar (IBAN, naam of genormaliseerde
                                   omschrijving), herkent week/maand/kwartaal/jaar (≥ 75 % regelmatig,
                                   bedragen binnen 20 % van de mediaan), enkel nog actieve reeksen
summaries.monthly_summary()        inkomsten/uitgaven/netto per maand, transfers apart
budgets.budget_status()            besteed vs. budget per maand
savings.goal_progress()            voortgang en benodigd bedrag per maand
```

Een fout in de nabewerking maakt een geslaagde import niet ongedaan; `process` kan altijd opnieuw.

## Claude MCP (Sprint 4)

```
Claude Code / Desktop ──stdio──> apps/mcp-server (node dist/index.js)
   tool (allowlist, zod-validatie) ──GET + Bearer fos_… ──> backend :8000 /mcp/<vast pad>
      require_mcp_token → query's/aggregaties in SQL/Python → geminimaliseerde JSON + meta
```

- `apps/mcp-server/src/tools/definitions.ts`: de allowlist (naam, beschrijving, invoerschema,
  vast backendpad). `src/services/api.ts` weigert elk ander pad en doet enkel `GET`.
- `src/server.ts`: registreert tools (read-only annotaties) en de prompt `maandrapport`, met
  serverinstructies: cijfers overnemen, niets herberekenen, periode en laatste import vermelden.
- Backend: `app/api/mcp.py` hergebruikt de rekenmotor (`get_monthly_summary`, budgetten,
  spaardoelen, terugkerende betalingen) en `app/analytics/insights.py`; schema's in
  `app/schemas/mcp.py`; bedragteksten via `app/core/formatting.py`.
- Tokens: `app/services/tokens.py` + CLI (`create-token`, `list-tokens`, `revoke-token`);
  `scripts/mcp-setup.sh` bouwt de server en zet het token in `~/.financeos/mcp-token`.

## Automatisering (Sprint 5)

```
backend (FINANCEOS_SCHEDULER=true, enkel in Docker Compose)
  APScheduler ── elke N min ──> import_scan: data/imports (read-only) → importer → melding
             └─ elk uur ─────> maintenance (inhaalcontroles, de Mac staat niet altijd aan):
                                 daily_checks   1×/dag: budgetten, prijswijzigingen, oude import,
                                                back-up-configuratie, sleutel, opschonen
                                 monthly_report vorige maand bewaren zodra die volledig is
                                 backup         als de laatste geslaagde ouder is dan het interval
                                 restore_test   als de laatste geslaagde ouder is dan N dagen
  elke taak → job_runs (run_job), fout → één foutmelding per taak per dag
```

- `app/scheduler.py`, `app/services/{jobs,import_scan,checks,reports,notifications,backup}.py`.
- Meldingen hebben een `dedup_key` (unieke index): dezelfde waarschuwing komt nooit dubbel.
- Back-ups: `pg_dump` uit een geëxporteerde snapshot → AES-256-GCM-bestand in `data/backups`
  (`pg_dump`/`pg_restore` 17 zitten in het backend-image). Formaat, hersteltest en herstel:
  [BACKUP.md](BACKUP.md).
- Webinterface: pagina's Meldingen (badge in de zijbalk), Rapporten en Systeem.
- Integratietests (`tests/integration`, `./scripts/integration-test.sh`) starten een aparte
  Compose-stack (project `financeos-it`, andere poorten, tijdelijke mappen en secrets) en testen
  de keten end-to-end via de frontend-proxy: aanmelden, automatische import, maskering,
  rapport, MCP-token + alle MCP-tools, back-up, hersteltest, herstel en de planner.

## Rekeningen en besparingen (Sprint 6)

- **Rekeningkeuze** (`app/analytics/scope.py`): `AccountScope` met `clause()` voor
  `Transaction.account_id` of `RecurringTransaction.account_id`. Standaard alle zichtbare
  rekeningen; `resolve_scope()` zet `account_id`/`account_kind` uit de API om
  (`app/api/scope.py`). Samenvattingen, reeksen, budgetten, inzichten en besparingen nemen een
  scope; MCP gebruikt altijd de standaard (verborgen rekeningen blijven buiten Claude).
- **Besparingskansen** (`app/analytics/opportunities.py`): live berekend uit terugkerende
  betalingen en maandtotalen per categorie; elke kans heeft een stabiele `key`, uitleg,
  zekerheid en onderbouwing in cijfers. Verbergen via `insight_dismissals`. Router
  `app/api/opportunities.py`, MCP-tool `get_savings_opportunities`, dagelijkse melding via
  `check_savings_opportunities()`.
- **Webinterface**: pagina's Besparen en Rekeningen; rekeningkeuze
  (`components/AccountScopeSelect.tsx`) op Overzicht, Budgetten en Besparen.

## Cashflowvoorspelling (Sprint 7)

- **Rekenmotor** (`app/analytics/forecast.py`, `cashflow_forecast()`): per rekening in de
  scope vanaf het laatst geïmporteerde saldo (plus latere verrichtingen zonder saldo), dag per
  dag tot 30/60/90 dagen na het recentste vertrekpunt:
  - terugkerende reeksen (niet genegeerd) herhalen zich met hun frequentie en laatste bedrag
    (`occurrence()` behoudt de dag van de maand); gemiste betalingen worden niet ingehaald;
  - variabele uitgaven = niet-terugkerende uitgaven van de 90 dagen ervoor (zonder
    `transfer`-categorieën) als gemiddelde per dag; eenmalige inkomsten tellen niet mee;
  - waarschuwing wanneer het saldo onder `accounts.low_balance_threshold` (standaard € 0) zakt.
  Rekeningen zonder saldo of in een andere munt worden met reden gemeld (`skipped`), nooit stil
  weggelaten. `is_stale` als het vertrekpunt meer dan 35 dagen oud is.
- **API**: `GET /forecast/cashflow` (`app/api/forecast.py`, `ScopeDep`); MCP-tool
  `get_cashflow_forecast` (`/mcp/cashflow-forecast`, altijd alle zichtbare rekeningen).
- **Meldingen**: `check_cashflow()` in de dagelijkse controles (horizon 30 dagen), één melding
  per rekening en vertrekpunt; niet bij verouderde gegevens.
- **Webinterface**: pagina Cashflow (`features/forecast/`) met grafiek (Recharts, trapvorm),
  opbouw, per rekening, verwachte vaste bedragen en methode; drempel instelbaar bij Rekeningen.

## Gegevensbeheer en gezin (Sprint 8)

- **Gegevensbeheer** (`app/services/data_admin.py`, router `/data`): `undo_import()`,
  `delete_account()` en `wipe_bank_data()` verwijderen in één transactie, schrijven een
  auditregel met aantallen en roepen daarna `process_all()` aan. `export_csv()` maakt een
  Excel-vriendelijke CSV met formule-injectiebescherming. Webinterface: pagina Gegevens
  (`features/data/`), "Ongedaan maken" in de importgeschiedenis en "Rekening verwijderen" bij
  Rekeningen.
- **Gezinsanalyse** (`app/analytics/household.py`): groepen = gezinsleden (via
  `accounts.owner_member_id`), "Gezamenlijk" (`kind = joint`) en "Niet toegewezen", elk als
  `AccountScope` binnen de zichtbare rekeningen. Cijfers komen uit `monthly_summary()`, dus
  dezelfde regels als het overzicht. De verdeling van de gezamenlijke kosten herkent bijdragen
  aan de tegenrekening (`counterparty_iban_hmac`) van een eigen rekening of een opgegeven
  rekeningnummer van een gezinslid; verwacht aandeel gelijk, volgens afgesproken percentages of
  naar inkomen (anders gelijk, met een notitie per reden). Het laatste gezinslid krijgt de rest,
  zodat de verwachte bedragen exact optellen tot de kosten.
- **API**: `/household/*` (`app/api/household.py`); MCP-tool `get_household_summary`
  (`/mcp/household`). Webinterface: pagina Gezin (`features/household/`), gezinslid kiezen bij
  Rekeningen.

## Thuisserver (Sprint 9)

- Dezelfde Compose-stack draait op een Linux-VM; `docs/DEPLOY.md` beschrijft Proxmox +
  Nginx Proxy Manager + Tailscale. Enkel de poort van de frontend is instelbaar
  (`FINANCEOS_FRONTEND_BIND`); NPM termineert TLS en stuurt door naar de frontend, die zoals
  altijd `/api/backend/*` naar de backend doorgeeft.
- Variant met NPM op dezelfde Docker-host: `docker-compose.npm-network.yml` hangt de frontend
  (alias `financeos`) in het netwerk van NPM, geactiveerd via `COMPOSE_FILE` in `.env`.
- Claude: de MCP-server blijft op de Mac (stdio) en gebruikt
  `https://<adres>/api/backend` als API-URL (`~/.financeos/api-url`, geschreven door
  `scripts/mcp-setup.sh --remote`). De frontend-proxy laat het bearer-token enkel door voor
  `GET mcp/*`.
- `FINANCEOS_ENV=production` schakelt de OpenAPI-pagina's van de backend uit.

## Omgevingen (Sprint 10)

- `FINANCEOS_ENV`: `development` (Mac), `test`, `production`. Productie en test draaien op
  dezelfde VM als aparte Compose-projecten (`financeos`, `financeos-test`) vanuit aparte
  kloons; de project-naam komt uit `COMPOSE_PROJECT_NAME` in `.env`.
- `app/services/demo.py` bouwt een fictieve KBC-export en leest die via de gewone importflow
  in (`python -m app.cli seed-demo`), zodat test dezelfde code doorloopt als productie.
- `GET /health` geeft `environment`; `components/EnvironmentBanner.tsx` toont in test een banner.
- `scripts/update.sh`: back-up → `git pull --ff-only` (of een opgegeven branch/tag) →
  `docker compose up -d --build --wait` → health. Volgende stappen: `docs/ROADMAP.md`.

## Meerdere gezinnen (Sprint 11)

- **Tenant = gezin.** Elke gegevensrij heeft `household_id`.
  - `require_user` en `require_mcp_token` (`app/api/deps.py`) koppelen de databasesessie van het
    verzoek aan het gezin van de gebruiker en aan de gebruiker als *kijker*.
  - Daarvoor dient `set_household()` in `app/db/tenant.py`.
- **Row Level Security.** De app-engine (`app/db/session.py`) doet `SET ROLE financeos_app` bij
  elke verbinding. Een `after_begin`-event zet `app.household_id` per transactie, en PostgreSQL
  filtert alles. `get_admin_engine()` (zonder rolwissel) dient enkel voor testopkuis;
  migraties en back-ups hebben hun eigen engines.
- **Privé-rekeningen.**
  - Een `do_orm_execute`-event voegt `with_loader_criteria` toe op `Account`, `Transaction` en
    `RecurringTransaction`: gedeelde rekeningen plus die van het eigen gezinslid.
  - `all_accounts(session)` en de decorator `@household_wide` schakelen dat uit voor import,
    `process_all()`, gegevensbeheer en de gezinsanalyse (enkel aggregaten).
  - Nieuwe ORM-queries zijn dus automatisch veilig. Ruwe `text()`-SQL op gegevens hoort niet in
    de app.
- **Achtergrond en CLI.**
  - `household_session(id)` geeft een sessie voor één gezin, zonder kijker.
  - De scheduler loopt `maintenance` per gezin (`maintenance_all`).
  - Importmap, back-up en hersteltest horen bij `FINANCEOS_OPERATOR_HOUSEHOLD`.
  - CLI-opdrachten nemen `--household` (standaard 1).
- **Nieuwe gezinnen.** `create_household()` (`app/services/households.py`) kopieert de
  sjablonen `category_templates` en `rule_templates` en maakt de instellingen aan. Via de CLI:
  `create-household "<naam>" <beheerder>`.
- **Frontend.**
  - `CurrentUserContext` (in `AuthGate`) geeft rol en gezinslid door. `useIsAdmin()` verbergt
    beheeracties.
  - `/uitnodiging` werkt zonder aanmelden.
  - De Gezin-pagina toont `UsersPanel`, en Rekeningen heeft de knop "Privé maken".

## Publieke dienst (Sprint 12)

```
internet ─HTTPS─► Cloudflare ─tunnel (cloudflared op de VM)─► frontend :3000 ─► backend ─► db
                                                     Mollie ─webhook─┘  │
                                                     SMTP ◄─verificatie/herstel─┘
```

- Twee schakelaars: `FINANCEOS_PUBLIC` (registratie, e-mailverificatie, verplichte 2FA voor
  beheerders, rate limiting per IP) en `FINANCEOS_BILLING` (plannen, limieten, Mollie,
  alleen-lezen). Standaard uit.
- `app/services/registration.py` (registreren, verifiëren, herstel), `auth_tokens.py`
  (eenmalige tokens), `mailer.py` (smtp/console/memory), `app/core/totp.py`,
  `app/core/ratelimit.py`.
- `app/services/billing.py`: `billing_state()` bepaalt status en alleen-lezen (periode +
  respijt); `start_checkout()` → Mollie eerste betaling (mandaat) → webhook →
  `handle_webhook()` vraagt de betaling op en start het maandabonnement bij Mollie;
  terugkerende betalingen verlengen de periode. `require_user` blokkeert wijzigingen bij
  alleen-lezen; limieten in `create_invitation`/`accept_invitation` en de importer.
- Frontend: publieke pagina's (`/registreren`, `/e-mail-bevestigen`, `/wachtwoord-vergeten`,
  `/wachtwoord-herstellen`, `/privacy`, `/voorwaarden`) buiten de AuthGate; `/account` en
  `/plan` voor aangemelde gebruikers; aanmelden in twee stappen.
