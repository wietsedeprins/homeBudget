# Roadmap: van persoonlijk platform naar dienst voor meerdere gezinnen

Op vraag van de gebruiker (december 2026) evolueert FinanceOS van een lokaal, persoonlijk
platform naar een **dienst voor meerdere gezinnen met een betaald abonnement**. Dat gebeurt
in drie sprints. Sprint 11 (meerdere gezinnen) is klaar; registratie en betalingen volgen in
Sprint 12. De bestaande
Mac-installatie blijft werken en wordt telkens mee bijgewerkt (`./scripts/update.sh`).

Wat blijft:
- uitsluitend lezen;
- geen KBC-inloggegevens;
- exacte decimalen;
- de database en de rekenlogica zijn de bron van waarheid;
- MCP enkel read-only.

## Sprint 10 – Omgevingen (klaar)

- Productie en test op dezelfde Proxmox-VM. Elk heeft een aparte kloon, een eigen `.env`, eigen
  secrets, een eigen Docker-project en een eigen database.
- In de test staan enkel fictieve demogegevens (`seed-demo`), met een gele banner op elke pagina.
- `scripts/update.sh`: back-up, code ophalen, opnieuw bouwen en de health controleren.
  Productie volgt enkel `main` of een tag.
- Volgorde bij een update: eerst test, dan productie, dan de Mac.

## Sprint 11 – Meerdere gezinnen en gebruikers (klaar)

Uitgevoerd zoals hieronder gepland. Verschillen met het plan:
- De scheiding tussen gezinnen zit in PostgreSQL Row Level Security (rol `financeos_app`,
  `FORCE`). Het privéfilter binnen een gezin zit in SQLAlchemy (`app/db/tenant.py`). Er is geen
  aparte `TenantScope`.
- Een rekening is van een gezinslid; een gebruiker wordt aan een gezinslid gekoppeld. Privé
  zetten kan enkel die gebruiker.
- Gezinnen maak je voorlopig via de CLI (`create-household`). Registratie volgt in Sprint 12.
- De importmap en back-ups horen bij het gezin van de beheerder van de installatie.

Oorspronkelijk plan:

**Model**
- `households` is de tenant.
- Gebruikers horen bij één gezin, met de rol `beheerder` of `lid`.
- Uitnodigingen gaan via een eenmalige link: het token wordt gehasht bewaard en verloopt.

**Scheiding tussen gezinnen**
- Elke gegevenstabel krijgt een `household_id` (NOT NULL): `bank_connections`, `accounts`,
  `imports`, `transactions`, eigen categorieën en regels, budgetten, spaardoelen, terugkerende
  reeksen, meldingen, rapporten, API-tokens, auditlog en gezinsleden.
- Op applicatieniveau combineert een `TenantScope` met de bestaande `AccountScope`.
- Als tweede verdedigingslijn komt **PostgreSQL Row Level Security**: per verzoek
  `SET LOCAL app.household_id`, met een database-rol voor de app die geen eigenaar van de
  tabellen is.
- Een generieke test loopt over alle routes (`api_routes()`) en eist dat gebruiker A nooit
  gegevens van gezin B ziet, ook niet via `/mcp`, exports of meldingen.

**Privé en gedeeld (gekozen optie)**
- Elke rekening heeft een eigenaar (een gebruiker of gezinslid) en een zichtbaarheid:
  - `privé`: de eigenaar ziet alles, de andere gezinsleden enkel aggregaten;
  - `gedeeld`: het hele gezin ziet alles.
- Gezamenlijke rekeningen zijn altijd gedeeld.
- De gezinsanalyse uit Sprint 8 werkt per gezin en respecteert die zichtbaarheid.

**Migratie**
- Alle bestaande gegevens gaan naar gezin 1, "Mijn gezin".
- Bestaande gebruikers worden beheerder.
- Je huidige gegevens (Mac en productie) blijven zo bewaard.

**Verder**
- MCP-tokens per gebruiker: Claude ziet wat die gebruiker ziet.
- Scheduler-taken (importscan, controles, rapporten) lopen per gezin.
- Export en verwijdering per gezin, zodat inzage, overdraagbaarheid en vergetelheid (AVG/GDPR)
  mogelijk zijn.
- Deduplicatie en de HMAC van rekeningnummers werken binnen het gezin.

## Sprint 12 – Publieke dienst met abonnement (klaar, versie 1.7)

Gekozen: **Mollie**, **Cloudflare Tunnel** (enkel productie; test blijft intern), plannen
**Proef (30 dagen) + Basis (€ 3/maand, 2 gebruikers, 4 rekeningen) + Plus (€ 6/maand,
6 gebruikers, onbeperkt rekeningen)**, aanpasbaar in de tabel `plans`.

Alles staat achter twee schakelaars, standaard **uit** (de Mac en de testomgeving veranderen
niet): `FINANCEOS_PUBLIC` en `FINANCEOS_BILLING`.

**Registratie en accounts**
- Publieke registratie (`/registreren`): nieuw gezin, registrant wordt beheerder, aanvaarden van
  voorwaarden en privacyverklaring. Antwoorden verraden niet of een e-mailadres al bestaat.
- E-mailverificatie verplicht vóór het aanmelden; wachtwoord vergeten met een link van 1 uur.
  Aanmelden met gebruikersnaam of e-mailadres.
- Tweestapsverificatie (TOTP, RFC 6238) met 10 herstelcodes; het geheim versleuteld (AES-GCM),
  herstelcodes enkel als hash, elke code één keer. **Verplicht voor beheerders** in de publieke
  modus (beheeracties geweigerd tot het ingesteld is), aangeraden voor iedereen.
- Mail via SMTP (`FINANCEOS_MAIL_BACKEND=smtp`); mails bevatten enkel een eenmalige link.

**Abonnementen**
- Proefperiode bij registratie; afrekenen bij Mollie (eerste betaling → Mollie-abonnement per
  maand). De webhook wordt nooit geloofd: FinanceOS vraagt elke betaling zelf op bij Mollie.
- Limieten: gebruikers (uitnodigingen) en rekeningen (een import die een rekening te veel zou
  toevoegen, wordt geweigerd).
- Mislukte betaling → "achterstallig"; na het einde van de periode + 7 dagen respijt wordt het
  gezin **alleen-lezen** (402): lezen, exporteren en wissen blijft altijd mogelijk, gegevens
  worden nooit automatisch gewist. Melding 3 dagen voor het einde.
- Het gezin van de uitbater (`FINANCEOS_OPERATOR_HOUSEHOLD`) en gezinnen via de CLI betalen niet.

**Publieke toegang**
- Rate limiting per IP (CF-Connecting-IP achter de tunnel) op aanmelden, registreren, herstel,
  2FA en uitnodigingen; HSTS; `GET /public/info`.
- Sjablonen voor privacyverklaring en voorwaarden (`/privacy`, `/voorwaarden`), duidelijk
  gemarkeerd: laten nakijken door een adviseur.
- Handleiding: `docs/DEPLOY.md`, deel 13 (Cloudflare Tunnel).

**Bewust niet in deze sprint** (kandidaten voor later): jaarplannen, facturen met btw
(Mollie levert betaalbewijzen; facturatie via je boekhouding), QR-code voor 2FA (sleutel en
`otpauth://`-link volstaan), WebAuthn/passkeys, automatisch opruimen van nooit bevestigde
registraties, rate limiting over meerdere backendprocessen (nu in het geheugen van één proces).
