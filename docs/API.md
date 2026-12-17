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
| GET | `/accounts` | Rekeningen met gemaskeerd nummer, aantal verrichtingen en laatst bekend (geïmporteerd) saldo |
| GET | `/transactions` | Filters: `account_id`, `date_from`, `date_to`, `q` (zoekt in omschrijving, tegenpartij, mededeling), `limit` (1–500), `offset`. Nieuwste eerst. |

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

## Geplande MCP-tools (read-only)

| Tool | Functie |
|---|---|
| get_accounts | Overzicht van gekoppelde rekeningen |
| get_balances | Laatst bekende geïmporteerde saldi |
| get_transactions | Transacties binnen een periode of filter |
| get_monthly_summary | Maandelijkse inkomsten, uitgaven, nettoresultaat |
| get_spending_by_category | Uitgaven per categorie |
| get_recurring_payments | Vermoedelijke vaste betalingen |
| get_budget_status | Budgetten en benutting |
| get_savings_progress | Voortgang spaardoelen |
| get_financial_insights | Vooraf berekende inzichten |
| generate_monthly_report | Maandrapport op basis van gecontroleerde cijfers |

Geen algemene SQL-tool, geen write-tools, geen willekeurige API-proxy.

## Voorbeeld `.mcp.json` (Sprint 4)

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
