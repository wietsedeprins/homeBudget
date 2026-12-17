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
