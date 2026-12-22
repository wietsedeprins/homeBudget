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

## Sprint 12 – Abonnement (betaalde dienst) (gepland)

**Abonnementen en betalingen**
- Plannen, bijvoorbeeld een proefperiode en "Gezin" per maand of per jaar, met limieten op het
  aantal gebruikers en rekeningen.
- Betalingen via een erkende betaaldienst. **Mollie** is aanbevolen voor België (Bancontact,
  SEPA-domiciliëring, terugkerende betalingen); Stripe Billing is het alternatief.
- FinanceOS bewaart nooit kaart- of rekeninggegevens van de betaling. De status komt via
  ondertekende webhooks in een tabel `subscriptions`.
- Verloopt een abonnement, dan wordt het gezin na een respijtperiode **alleen-lezen**.
  Gegevens worden nooit automatisch gewist; dat gebeurt enkel op vraag van het gezin.

**Registratie en accounts**
- Publieke registratie met verificatie van het e-mailadres.
- Wachtwoord vergeten.
- Tweestapsverificatie (TOTP), aanbevolen voor iedereen en verplicht voor beheerders.
- Dit vereist een mailprovider (SMTP).

## Belangrijk vóór Sprint 12: dit verandert de risico's

1. **Publiek bereikbaar.** Betalende gezinnen moeten via internet kunnen inloggen. Dat breekt
   met "enkel LAN/Tailscale" uit Sprint 9.
   - Mogelijkheden: Cloudflare Tunnel, of poort 443 enkel naar NPM voor productie. De test blijft
     intern.
   - Nodig: rate limiting per IP (nu per gebruikersnaam en in het geheugen), fail2ban of een WAF,
     monitoring, back-ups buiten huis (3-2-1) en een update- en patchbeleid.
2. **Hosting.** Een homelab is geschikt om te starten, maar voor klanten tellen
   beschikbaarheid (stroom, internet) en aansprakelijkheid. Dankzij Docker is een overstap naar
   een VPS in de EU later eenvoudig.
3. **Wettelijk (België/EU).** Je verwerkt financiële gegevens van anderen. Daarvoor zijn nodig:
   - privacyverklaring, algemene voorwaarden en een verwerkersovereenkomst;
   - een register van verwerkingsactiviteiten en een DPIA (sterk aanbevolen bij financiële
     gegevens);
   - een ondernemingsnummer en btw-facturatie.

   De CSV-upload door de gebruiker zelf is geen PSD2-rekeninginformatiedienst, maar laat dit
   bevestigen door een adviseur, zeker vóór een eventuele Open Banking-koppeling.
4. **Merknaam.** Gebruik "KBC" niet in de productnaam of in marketing, om geen band met de bank
   te suggereren. Spreek van "ondersteunt CSV-exports van KBC".

## Open beslissingen voor Sprint 12

- Betaaldienst: Mollie of Stripe.
- Prijs, proefperiode en limieten per plan.
- Publieke toegang: Cloudflare Tunnel of port forwarding.
- Mailprovider.
- Onderneming en facturatie.
