# API & MCP-tools

De volledige, actuele specificatie staat in OpenAPI op http://127.0.0.1:8000/docs.

## Endpoints

| Methode | Pad | Beschrijving |
|---|---|---|
| GET | `/health` | Liveness: `{"status":"ok","service":"financeos-backend","version":"…"}` |
| GET | `/health/ready` | Readiness: database bereikbaar + huidige migratierevisie; `503` als de database onbereikbaar is |
| GET | `/api/health` (frontend, poort 3000) | Liveness van de Next.js-server |
| POST | `/imports` | Upload (multipart): `file` (.csv, max. 10 MB), `provider` (standaard `kbc_csv`). Antwoordt `201` met de importregistratie, ook als de import geweigerd werd (`status: failed` + `errors`). `400` bij verkeerd bestandstype, `413` te groot, `503` als `FINANCEOS_SECRET_KEY` ontbreekt. |
| GET | `/imports?limit=50` | Importgeschiedenis, nieuwste eerst |
| GET | `/imports/{id}` | Eén import met fouten en waarschuwingen |
| GET | `/accounts` | Rekeningen met gemaskeerd nummer, `kind`, `is_hidden`, aantal verrichtingen en laatst bekend (geïmporteerd) saldo |
| PATCH | `/accounts/{id}` | `name` (max. 100, leeg = geen naam), `kind` (`checking`/`savings`/`joint`/`other`), `is_hidden`, `low_balance_threshold` (decimale string, max. 2 decimalen, mag negatief; `null` = € 0). Enkel lokaal; auditlog zonder waarden |
| GET | `/transactions` | Filters: `account_id`, `account_kind`, `date_from`, `date_to`, `q` (zoekt in omschrijving, tegenpartij, mededeling), `limit` (1–500), `offset`. Nieuwste eerst. |

### Authenticatie (Sprint 3)

Alle endpoints behalve `/health*` en `/auth/*` vereisen een sessiecookie (`financeos_session`);
zonder geldige sessie antwoorden ze `401`.

| Methode | Pad | Beschrijving |
|---|---|---|
| GET | `/auth/status` | `{setup_required, authenticated, username}` |
| POST | `/auth/setup` | `{username, password}`: eerste gebruiker (enkel als er nog geen is, anders `409`); wachtwoord ≥ 12 tekens (`422`) |
| POST | `/auth/login` | `{username, password}`: zet de sessiecookie; `401` bij fout, `429` na 5 fouten (1 minuut) |
| POST | `/auth/logout` | Beëindigt de sessie (`204`) |

De webinterface roept de API aan via de frontend: `http://127.0.0.1:3000/api/backend/<pad>`.
Met curl rechtstreeks op de backend:

```bash
curl -c /tmp/fos.cookies -H 'Content-Type: application/json' \
  -d '{"username":"<naam>","password":"<wachtwoord>"}' http://127.0.0.1:8000/auth/login
curl -b /tmp/fos.cookies http://127.0.0.1:8000/summary/monthly
```

### Finance Engine (Sprint 2)

| Methode | Pad | Beschrijving |
|---|---|---|
| GET/POST | `/categories` | Lijst / nieuwe categorie (`409` bij dubbele naam) |
| PATCH/DELETE | `/categories/{id}` | Wijzigen / verwijderen (systeemcategorie verwijderen → `400`) |
| GET/POST | `/rules` | Categorisatieregels; IBAN-regels worden gehasht, het antwoord toont het gemaskeerde nummer |
| PATCH/DELETE | `/rules/{id}` | Regel wijzigen / verwijderen; daarna wordt alles opnieuw gecategoriseerd |
| POST | `/categorize` | Regels opnieuw toepassen en terugkerende betalingen opnieuw detecteren |
| PATCH | `/transactions/{id}` | `{category_id, create_rule}`: manuele categorie (`null` = terug naar automatisch); `create_rule` maakt een regel op tegenrekening of tegenpartij |
| GET | `/recurring?status=` | Terugkerende betalingen (standaard zonder `ignored`), incl. `price_changed` |
| PATCH | `/recurring/{id}` | Status (`confirmed`/`ignored`), naam, categorie |
| GET/POST | `/budgets` | Budgetten (enkel uitgavencategorieën) |
| PATCH/DELETE | `/budgets/{id}` | Budget wijzigen / verwijderen |
| GET | `/budgets/status?month=YYYY-MM` | Besteed, resterend, percentage en status (`ok`/`warning` ≥ 80 %/`over`) |
| GET/POST | `/savings-goals` | Spaardoelen met voortgang en benodigd bedrag per maand |
| PATCH/DELETE | `/savings-goals/{id}` | Spaardoel wijzigen / verwijderen |
| GET | `/summary/monthly?month=&currency=&account_id=` | Inkomsten, uitgaven, netto, transfers, per categorie met vorige maand, `data` (eerste/laatste verrichting, laatste import). Standaard de maand van de laatste verrichting. |
| GET | `/summary/series?end_month=&months=` | Maandreeks (ook lege maanden) |

`/transactions` heeft extra filters: `category_id`, `uncategorized`, `recurring`.

Bedragen worden als decimale strings geserialiseerd (`"-123.45"`), nooit als JSON-getal.
Importeren wijzigt enkel de lokale database; er is geen enkele schrijfactie richting de bank.

Er bestaan geen betaal- of overschrijvingsendpoints; een test bewaakt dit.

### Rekeningkeuze en besparingskansen (Sprint 6)

Analyse-endpoints aanvaarden een rekeningkeuze: `account_id` (herhaalbaar) of `account_kind`.
Zonder keuze tellen **alle niet-verborgen** rekeningen; een expliciet gekozen rekening telt ook
als ze verborgen is. Geldt voor `/summary/monthly`, `/summary/series`, `/budgets/status`,
`/savings/opportunities`, `/forecast/cashflow` en (enkel als filter) `/recurring` en `/transactions`
(`account_kind`). Onbekende rekening of soort: `422`.

| Methode | Pad | Beschrijving |
|---|---|---|
| GET | `/savings/opportunities` | Besparingskansen met `total_yearly`, periode, `method` en per kans `key`, `kind`, `title`, `explanation`, `confidence` (`high`/`medium`/`low`), `monthly_saving`/`yearly_saving` (of `null`), `evidence` (label + bedrag/tekst), `link`, `dismissed` |
| POST | `/savings/opportunities/dismiss` | `{"key": "…"}`: kans verbergen (telt niet meer in het totaal) |
| POST | `/savings/opportunities/restore` | `{"key": "…"}`: verborgen kans terugzetten |

### Cashflowvoorspelling (Sprint 7)

| Methode | Pad | Beschrijving |
|---|---|---|
| GET | `/forecast/cashflow` | `days` = 30, 60 of 90 (standaard 90; anders `422`) + rekeningkeuze. Verwacht saldo vanaf het laatst geïmporteerde saldo: `start_date`/`end_date`, `start_balance`, `expected_income`, `expected_fixed`, `expected_variable`, `end_balance`, `lowest_balance`/`lowest_date`, `is_stale`, `points` (saldo per dag, totaal), `accounts` (per rekening incl. `threshold` en `below_threshold_date`), `events` (verwachte terugkerende bedragen), `warnings`, `skipped` (rekeningen zonder saldo of in een andere munt, met reden) en `method` |

Eindsaldo = vertrekpunt + inkomsten + vaste uitgaven + variabele uitgaven (exact, in Python).

Soorten kansen (`app/analytics/opportunities.py`), over de laatste 12 volledige maanden:

| `kind` | Regel | Besparing |
|---|---|---|
| `duplicate_subscription` | zelfde terugkerende betaling vanaf meerdere rekeningen | jaarkost van alle behalve de duurste |
| `subscription_overlap` | ≥ 2 diensten in Abonnementen of Telecom & internet | jaarkost van de goedkoopste |
| `price_increase` | vaste prijs (2 gelijke betalingen) werd het laatste halfjaar duurder | meerkost per jaar |
| `category_above_baseline` | laatste 3 maanden ≥ € 15 én ≥ 15 % per maand boven het eigen gemiddelde (≥ 3 maanden ervoor); niet voor Wonen/Belastingen | verschil x 12 |
| `bank_costs` | bankkosten ≥ € 30 in de periode | geen bedrag (hangt af van de formule) |

Een kans krijgt een nieuwe `key` als ze inhoudelijk verandert (bv. nieuwe prijs), en verschijnt
dan opnieuw. Nieuwe kansen vanaf € 50 per jaar geven één melding (dagelijkse controle).

### Automatisering (Sprint 5)

Allemaal met aanmelding. Herstellen van een back-up kan bewust **niet** via de API.

| Methode | Pad | Beschrijving |
|---|---|---|
| GET | `/notifications?unread_only=&limit=` | Meldingen (nieuwste eerst) + `unread` |
| GET | `/notifications/unread-count` | `{"unread": n}` (badge in de zijbalk) |
| POST | `/notifications/{id}/read` | Eén melding als gelezen markeren |
| POST | `/notifications/read-all` | Alles als gelezen markeren |
| GET | `/reports` | Bewaarde rapporten (zonder inhoud) |
| POST | `/reports/monthly?month=YYYY-MM` | Maandrapport (her)genereren en bewaren, `201` |
| GET | `/reports/{id}` | Rapport met inhoud (zelfde structuur als MCP `generate_monthly_report`) |
| GET | `/reports/{id}/markdown` | Rapport als Markdown-download |
| GET | `/system/status` | Importmap, laatste importscan, back-ups (bestanden, laatste back-up/hersteltest), recente taken |
| POST | `/system/import-scan` | Importmap nu scannen |
| POST | `/system/backup` | Nu een versleutelde back-up maken (`FINANCEOS_BACKUP_PASSPHRASE` vereist) |
| POST | `/system/restore-test` | Laatste back-up nu testen |

De `POST /system/*`-acties geven de taakregistratie terug (`status` `ok`/`failed` + bericht).

### CLI (`docker compose exec backend python -m app.cli …`)

| Commando | Doel |
|---|---|
| `import <bestand>…` | Bankbestand(en) importeren |
| `process` | Categorieën en terugkerende betalingen herberekenen |
| `set-password <gebruiker>` | Gebruiker aanmaken of wachtwoord resetten |
| `create-token` / `list-tokens` / `revoke-token <naam>` | MCP-tokens |
| `scan-imports` | Importmap nu scannen |
| `report YYYY-MM` | Maandrapport opslaan of vernieuwen |
| `backup` / `restore-test` | Back-up maken / testen |
| `maintenance` | Alle geplande controles nu (dagelijkse controles, rapport, back-up, hersteltest) |
| `restore <bestand> [--yes]` | Back-up terugzetten, zie [BACKUP.md](BACKUP.md) |

## MCP-API (`/mcp/*`, Sprint 4)

Aparte, **uitsluitend lezende** router voor de MCP-server. Authenticatie met een API-token
(`Authorization: Bearer fos_…`), niet met de sessiecookie; het token geeft geen toegang tot
andere routes en omgekeerd. Elke route is `GET`.

Elk antwoord bevat `meta`: bronvermelding ("laatst geïmporteerd, geen live saldo"), de periode,
eerste/laatste verrichtingsdatum, tijdstip van de laatste import en `generated_at`.

| Pad | Parameters | Inhoud |
|---|---|---|
| `/mcp/balances` | – | Saldo per rekening (gemaskeerd nummer), totaal per munt |
| `/mcp/transactions` | `date_from`, `date_to` (standaard 30 dagen tot de laatste verrichting), `category` (naam of "Zonder categorie"), `q` (2–60 tekens), `direction` (`in`/`out`), `order` (`date`/`amount`), `limit` (1–100, standaard 25) | Geminimaliseerde verrichtingen + `total_matching`, `income_total`, `expense_total` (in SQL) |
| `/mcp/summary/monthly` | `month` (JJJJ-MM) | Maandresultaat, per categorie, vorige maand, `partial_month` |
| `/mcp/spending/categories` | `month`, `months` (1–12) | Uitgaven per categorie over de periode, aandeel en maandgemiddelde |
| `/mcp/recurring` | – | Vaste betalingen/inkomsten, maandequivalent, prijswijzigingen |
| `/mcp/budgets` | `month` | Budgetten: besteed, resterend, status |
| `/mcp/savings` | – | Spaardoelen en benodigd bedrag per maand |
| `/mcp/insights` | `month` | Vooraf berekende inzichten (zie hieronder) |
| `/mcp/report/monthly` | `month` | Alles voor een maandrapport + schrijfinstructies |
| `/mcp/savings-opportunities` | – | Besparingskansen met onderbouwing, zonder door de gebruiker verborgen kansen (Sprint 6) |
| `/mcp/cashflow-forecast` | `days` (30/60/90) | Cashflowvoorspelling van de zichtbare rekeningen: totalen, saldo per week, per rekening, max. 30 eerstvolgende bedragen, methode (Sprint 7) |

Verborgen rekeningen (`is_hidden`) zitten in geen enkele MCP-tool.

**Dataminimalisatie:** geen tegenrekeningnummers, geen vrije mededelingen, cijferreeksen van 6+
cijfers (kaart-, klant-, referentienummers) worden `…`, omschrijvingen max. 80 tekens, max.
100 verrichtingen per oproep.

**Inzichten** (`app/analytics/insights.py`, live berekend): negatief maandresultaat, uitgaven
>115 % van het gemiddelde van de vorige (max. 3) maanden, categorie ≥ € 25 én ≥ 20 % hoger/lager
dan vorige maand, budget overschreden/bijna op, prijswijziging van een vaste betaling,
niet-gecategoriseerde verrichtingen.

## MCP-tools (`apps/mcp-server`)

TypeScript-server (stdio) met een vaste allowlist; elke tool roept exact één `/mcp`-pad aan.

| Tool | Backend |
|---|---|
| get_balances | `/mcp/balances` |
| get_transactions | `/mcp/transactions` |
| get_monthly_summary | `/mcp/summary/monthly` |
| get_spending_by_category | `/mcp/spending/categories` |
| get_recurring_payments | `/mcp/recurring` |
| get_budget_status | `/mcp/budgets` |
| get_savings_progress | `/mcp/savings` |
| get_financial_insights | `/mcp/insights` |
| generate_monthly_report | `/mcp/report/monthly` |
| get_savings_opportunities | `/mcp/savings-opportunities` |
| get_cashflow_forecast | `/mcp/cashflow-forecast` |

Prompt: `maandrapport` (optioneel `month`). Alle tools zijn gemarkeerd als `readOnlyHint`,
niet-destructief en idempotent. Geen algemene SQL-tool, geen write-tools, geen willekeurige
API-proxy. (`get_accounts` uit het ontwerp is opgenomen in `get_balances`.)

Configuratie (environment):

| Variabele | Standaard | |
|---|---|---|
| `FINANCEOS_API_URL` | `http://127.0.0.1:8000` | http enkel voor localhost, anders https |
| `FINANCEOS_API_TOKEN` | – | Token; anders uit het tokenbestand |
| `FINANCEOS_API_TOKEN_FILE` | `~/.financeos/mcp-token` | Moet rechten 600 hebben |
| `FINANCEOS_API_TIMEOUT_MS` | `15000` | |

### Installatie

```bash
docker compose up -d
./scripts/mcp-setup.sh            # bouwt de server, maakt token 'claude', schrijft ~/.financeos/mcp-token
```

Tokens beheren: `docker compose exec backend python -m app.cli list-tokens | revoke-token <naam> | create-token <naam>`.

**Claude Code:** `.mcp.json` in de root van de repository (wordt bij de eerste start ter
goedkeuring aangeboden):

```json
{
  "mcpServers": {
    "financeos": {
      "command": "node",
      "args": ["apps/mcp-server/dist/index.js"],
      "env": { "FINANCEOS_API_URL": "http://127.0.0.1:8000" }
    }
  }
}
```

**Claude Desktop:** `~/Library/Application Support/Claude/claude_desktop_config.json`, met een
absoluut pad:

```json
{
  "mcpServers": {
    "financeos": {
      "command": "node",
      "args": ["/pad/naar/homeBudget/apps/mcp-server/dist/index.js"]
    }
  }
}
```
