# Security review – versie 1.0 (Sprint 5)

Datum: december 2026. Scope: de volledige repository (backend, frontend, MCP-server, Docker
Compose, scripts) tegen de eisen in `SECURITY.md` en het ontwerpdocument. Methode: code
doorgelezen per vertrouwensgrens, geautomatiseerde controles (tests, dependency-audits) en
integratietests tegen een draaiende stack.

## Vertrouwensgrenzen

| Grens | Bescherming |
|---|---|
| Browser → frontend | Aanmelden verplicht, sessiecookie `HttpOnly` + `SameSite=Strict`, Origin-controle, CSP |
| Frontend → backend | Vaste proxy `/api/backend/*`, beperkte headers, padvalidatie; enkel Docker-netwerk |
| Claude → MCP-server → backend | Allowlist van 9 read-only tools, enkel `GET /mcp/*`, API-token (hash), minimalisatie |
| Bestanden → import | Strikte validatie, alles-of-niets, read-only mount, max. 10 MB |
| Database / back-ups | Enkel `127.0.0.1`, wachtwoord verplicht, back-ups AES-256-GCM |

## Bevindingen

| # | Onderdeel | Bevinding | Ernst | Status |
|---|---|---|---|---|
| 1 | Logging | `logger.exception` in de importer en de standaardafhandeling van onverwachte fouten logden de volledige foutboodschap; PostgreSQL-fouten kunnen daarin waarden uit verrichtingen tonen (`DETAIL: Key (...)=(...)`). | Middel | Opgelost: `safe_logging.describe()` (type + locatie), middleware vangt onverwachte fouten op; test bewaakt dit |
| 2 | Logging | Alembic schakelde bij migraties in hetzelfde proces bestaande loggers uit (`disable_existing_loggers`), waardoor app-logs verdwenen. | Laag | Opgelost in `alembic/env.py` |
| 3 | HTTP | Backend-antwoorden met financiële gegevens hadden geen `Cache-Control: no-store`. | Laag | Opgelost (+ `nosniff`, `DENY`, `no-referrer`) |
| 4 | Frontend | Geen Content-Security-Policy. | Laag | Opgelost in productie (`next.config.ts`) |
| 5 | Containers | Containers draaiden met standaard Linux-capabilities en schrijfbaar root-bestandssysteem. | Laag | Opgelost: `cap_drop: ALL`, `no-new-privileges`, backend `read_only` |
| 6 | Secrets | Een zwakke of standaard `FINANCEOS_SECRET_KEY` (`change-me`) werd niet gesignaleerd. | Laag | Opgelost: melding; `scripts/setup.sh` genereert sterke secrets |
| 7 | Back-ups | Er bestonden geen back-ups. | Hoog (beschikbaarheid) | Opgelost: dagelijks versleuteld, wekelijks hersteltest, herstel via CLI |
| 8 | Tests | Route-guardtests waren sinds FastAPI 0.168 leeg (gevonden in Sprint 4). | Middel | Opgelost in Sprint 4 (`tests/routes.py`); nieuwe routers vallen er automatisch onder |
| 9 | Groei | Het takenlogboek groeide met elke importscan (~100.000 rijen/jaar). | Laag | Opgelost: automatische opschoning |

Gecontroleerd en in orde (geen actie): geen betaal-/overschrijvingsroutes (test), alle
data-routes vereisen aanmelding (test), MCP-token geeft geen toegang tot gewone routes
(test), IBAN's enkel als HMAC + gemaskeerd opgeslagen (test), geen KBC-inloggegevens of
browserautomatisatie, `.env`/data/back-ups in `.gitignore`, poorten enkel op `127.0.0.1`,
wachtwoorden met scrypt, sessietokens en API-tokens enkel als hash, brute-force-vertraging
bij aanmelden, bedragen overal `Decimal`/`NUMERIC`/BigInt.

## Dependency-audits

| Onderdeel | Hulpmiddel | Resultaat |
|---|---|---|
| Backend (uv.lock) | `pip-audit` | Geen bekende kwetsbaarheden |
| Frontend | `npm audit` | 0 kwetsbaarheden |
| MCP-server | `npm audit` | 0 kwetsbaarheden |

Opnieuw uitvoeren:

```bash
cd apps/backend && uv export --frozen --no-hashes > /tmp/req.txt && uvx pip-audit -r /tmp/req.txt --no-deps --disable-pip
cd apps/frontend && npm audit
cd apps/mcp-server && npm audit
```

## Restrisico's en aanbevelingen

- **Mac zelf**: wie toegang heeft tot je aangemelde Mac-account kan `.env`, back-ups en het
  MCP-token lezen. Gebruik FileVault, een schermvergrendeling en een sterk Mac-wachtwoord.
- **Back-ups op dezelfde schijf** beschermen niet tegen diefstal of een defecte schijf. Kopieer
  `data/backups` regelmatig naar een externe schijf of versleutelde cloudopslag (de bestanden
  zijn al versleuteld).
- **Claude-context**: wat Claude via de tools ziet, gaat naar Anthropic volgens je
  Claude-abonnement. De tools geven enkel geminimaliseerde gegevens; vraag liever aggregaten.
- **`script-src 'unsafe-inline'`** in de CSP is nodig voor Next.js zonder nonces; er worden
  geen externe scripts geladen. Nonces kunnen later.
- **Eén gebruiker, geen 2FA**: voldoende voor een lokaal draaiende toepassing op `127.0.0.1`.
  Bij publieke hosting (VPS) eerst HTTPS, `FINANCEOS_COOKIE_SECURE=true` en extra
  authenticatie toevoegen.
