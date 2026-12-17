# Security

| Onderdeel | Vereiste |
|---|---|
| Banktoegang | Read-only; geen betaal- of overschrijvingsfunctionaliteit |
| KBC-login | Nooit opvragen of opslaan; geen browserautomatisatie |
| Secrets | Environment variables; `.env` niet in Git |
| Database | Niet publiek bereikbaar; poorten alleen op `127.0.0.1` |
| Webinterface | Authenticatie en sessiebeveiliging |
| Back-ups | Versleuteld, met periodieke hersteltest |
| AI | Dataminimalisatie en beperkte context |
| MCP | Allowlist van read-only tools; geen SQL-write of generieke toegang |
| Logging | Geen volledige rekeningnummers of gevoelige transactiegegevens |

## Gegevens in Git

- Nooit echte bankexports, back-ups of `.env` committen (`data/` staat in `.gitignore`).
- Tests en voorbeelden gebruiken uitsluitend fictieve data.

## Huidige maatregelen (Sprint 0)

- Alle Compose-poorten zijn gebonden aan `127.0.0.1`.
- `POSTGRES_PASSWORD` is verplicht (Compose weigert te starten zonder).
- Containers draaien als niet-root gebruiker; de importmap is read-only gemount in de backend.
- Databasewachtwoord als `SecretStr`; foutmeldingen van de readiness-check loggen enkel het fouttype.
- `app/core/masking.py` maskeert IBAN's (`BE** **** **** 1234`) voor logs en weergave.
- Frontend stuurt security headers (`X-Frame-Options: DENY`, `nosniff`, `no-referrer`) en geen `X-Powered-By`.
- Test `test_no_payment_or_transfer_routes` faalt zodra een betaal-/overschrijvingsroute zou bestaan.

## Maatregelen Sprint 1 (import)

- Rekeningnummers (eigen en tegenpartij) worden enkel als HMAC-SHA256 (`FINANCEOS_SECRET_KEY`) en
  gemaskeerd opgeslagen; een test controleert dat geen volledig IBAN in de database staat.
- Naam van de rekeninghouder, adres en BIC van de tegenpartij worden niet bewaard.
- Fout- en waarschuwingsberichten bevatten geen bedragen, rekeningnummers of celwaarden.
- Logs bevatten enkel import-ID's en tellingen.
- Upload: enkel `.csv`/`.txt`, max. 10 MB (`FINANCEOS_MAX_UPLOAD_BYTES`), bestandsnaam wordt
  ontdaan van paden.
- Een import is alles-of-niets; bij een interne fout wordt alles teruggedraaid.
- De importmap is read-only gemount in de backendcontainer.

**Let op:** `FINANCEOS_SECRET_KEY` niet wijzigen na de eerste import. Bewaar hem bij de back-ups:
zonder deze sleutel worden bestaande rekeningen bij een nieuwe import niet meer herkend.

## Maatregelen Sprint 2 (Finance Engine)

- Regels op tegenrekening slaan enkel de HMAC op; de API toont alleen het gemaskeerde nummer.
- Interne overschrijvingen worden herkend via HMAC-vergelijking, zonder volledige IBAN's.
- Nieuwe endpoints wijzigen enkel lokale gegevens (categorieën, regels, budgetten, spaardoelen);
  er komt geen enkele schrijfactie richting de bank bij.
- Logs van de nabewerking bevatten enkel tellingen.

## Maatregelen Sprint 3 (webinterface)

- **Aanmelden verplicht**: alle data-endpoints vereisen een sessie (`require_user`); enkel
  `/health*` en `/auth/*` zijn open. Een test controleert dit voor elke route.
- Eén lokale gebruiker, aangemaakt bij de eerste start (`POST /auth/setup`, kan enkel zolang er
  geen gebruiker is) of via `python -m app.cli set-password <naam>` (ook om te resetten; alle
  sessies vervallen dan). Dit is een FinanceOS-account, nooit de KBC-login.
- Wachtwoorden: scrypt (n=2^15, r=8, p=1, 16 bytes zout), minstens 12 tekens; onbekende
  gebruikersnamen kosten even veel tijd als een fout wachtwoord.
- Sessies: willekeurig token (32 bytes) in een cookie `HttpOnly`, `SameSite=Strict`, `Path=/`;
  in de database staat enkel de SHA-256 van het token, met vervaldatum
  (`FINANCEOS_SESSION_HOURS`, standaard 12). `FINANCEOS_COOKIE_SECURE=true` achter HTTPS.
- Na 5 mislukte pogingen wordt een gebruikersnaam een minuut geblokkeerd (`429`).
- CSRF: naast `SameSite=Strict` weigeren backend en frontend-proxy wijzigende verzoeken met een
  vreemde `Origin`.
- De browser praat enkel met de frontend (`/api/backend/*`); die stuurt door naar de backend
  met een beperkte set headers (cookie, content-type, accept) en weigert paden met `..` of
  andere speciale tekens. CORS is daardoor niet nodig voor de webinterface.
- Audit-log voor het aanmaken van de gebruiker en wachtwoordwijzigingen (zonder details).

Nog te doen: API-token voor de MCP-server (Sprint 4), versleutelde back-ups (Sprint 5).
