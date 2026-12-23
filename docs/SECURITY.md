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

## Maatregelen Sprint 4 (Claude MCP)

- De MCP-server praat enkel met de backend-API, nooit met de database, en enkel met de
  `/mcp/*`-router: alle routes `GET`, beveiligd met `require_mcp_token`.
- API-tokens (`fos_` + 32 willekeurige bytes) worden via de CLI aangemaakt en één keer getoond;
  de database bewaart enkel de SHA-256 en een prefix ter herkenning, plus `last_used_at`.
  Intrekken met `revoke-token`; aanmaken en intrekken staan in de audit-log.
- Token en sessie zijn gescheiden: het token opent geen gewone data-routes, een sessiecookie
  opent `/mcp` niet.
- Het token staat buiten de repository in `~/.financeos/mcp-token`; de MCP-server weigert het
  bestand als het leesbaar is voor anderen (rechten ≠ 600) en toont het token nooit in fouten.
- De MCP-server kent een vaste allowlist van 9 read-only tools op vaste paden, enkel `GET`,
  geen redirects, time-out; http enkel naar localhost, anders https.
- Dataminimalisatie: geen tegenrekeningnummers of vrije mededelingen, lange cijferreeksen
  gemaskeerd, ingekorte omschrijvingen, max. 100 verrichtingen; liever aggregaten.
  Elk antwoord vermeldt periode en laatste import, en dat het geen live saldo is.
- Cijfers worden door de backend berekend; de serverinstructies en het rapport vragen Claude
  ze over te nemen en niets zelf uit te rekenen, geen beleggingsadvies te geven en nooit
  betalingen voor te stellen.
- Logs van `/mcp` bevatten enkel het pad en de tokenprefix.
- **Route-bewaking gerepareerd:** in FastAPI 0.168 staan ingesloten routers niet meer als
  losse `APIRoute` in `app.routes`, waardoor de testen op login en verboden routes niets meer
  controleerden. `tests/routes.py` overloopt nu de effectieve routes (incl. dependencies) en de
  testen eisen een minimumaantal routes, zodat dit niet meer ongemerkt kan gebeuren.

## Maatregelen Sprint 5 (automatisering, back-ups, review)

- **Versleutelde back-ups** (`app/services/backup.py`): `pg_dump` (custom format) uit één
  databasesnapshot, versleuteld met AES-256-GCM; sleutel via scrypt (n=2^15, r=8, p=1) uit
  `FINANCEOS_BACKUP_PASSPHRASE` (min. 16 tekens) met een willekeurig zout per bestand. GCM
  detecteert elke wijziging of een verkeerde wachtwoordzin. Onversleuteld staat enkel het
  formaat-ID in het bestand; bestanden krijgen rechten 600 en worden atomair geschreven.
- **Hersteltest** (wekelijks): de laatste back-up wordt ontsleuteld, in een tijdelijke database
  teruggezet en per tabel vergeleken met het manifest (rijen en schemaversie); daarna wordt
  de tijdelijke database verwijderd. Een afwijking geeft een foutmelding.
- **Herstellen** kan enkel via de CLI (`python -m app.cli restore`), met bevestiging, nooit via
  de API. Eerst in een aparte database hersteld en gecontroleerd, pas dan worden de namen
  gewisseld; de vorige database blijft bewaard. Een andere `FINANCEOS_SECRET_KEY` dan bij de
  back-up wordt gedetecteerd (vingerafdruk in het manifest) en geweigerd.
- **Importdetectie** leest enkel de read-only gemounte importmap, verplaatst of wist niets en
  herkent bestanden aan hun SHA-256 (nooit dubbel). Meldingen bevatten aggregaten, nooit
  rekeningnummers of individuele verrichtingen.
- **Logging zonder gegevens**: onverwachte fouten (API, importer, geplande taken) worden gelogd
  als fouttype + bestand/regel (`app/core/safe_logging.py`), nooit met de foutboodschap: die kan
  bij databasefouten waarden uit verrichtingen bevatten. De API antwoordt dan "Interne fout.".
- **HTTP-headers**: de backend stuurt `Cache-Control: no-store`, `nosniff`, `X-Frame-Options:
  DENY` en `Referrer-Policy: no-referrer`; de frontend in productie ook een strikte
  Content-Security-Policy (enkel eigen bronnen, `frame-ancestors 'none'`).
- **Containers**: `no-new-privileges`, alle Linux-capabilities weg (backend, frontend), backend
  met read-only root-bestandssysteem (`/tmp` als tmpfs), niet-root gebruikers.
- **Zwakke sleutel**: een `FINANCEOS_SECRET_KEY` korter dan 32 tekens of een standaardwaarde
  geeft een melding (niet blokkerend: wijzigen na de eerste import maakt rekeningen
  onherkenbaar).
- **Integratietests** draaien in een aparte stack met willekeurige secrets en fictieve data;
  ze controleren o.a. dat geen volledig IBAN in API-antwoorden, meldingen of rapporten staat.

Volledige review met bevindingen en restrisico's: [SECURITY_REVIEW.md](SECURITY_REVIEW.md).

## Maatregelen Sprint 6 (rekeningen, besparingen)

- **Verborgen rekeningen** zijn ook een privacy-instrument: ze tellen niet mee in analyses en
  zitten in geen enkele MCP-tool (saldi, verrichtingen, abonnementen, rapporten, besparingen).
- Rekeningen wijzigen is **enkel lokaal** (naam, soort, verbergen); het auditlog bewaart enkel
  welke velden wijzigden, nooit de naam.
- Besparingskansen bevatten handelaarsnamen en bedragen (zoals de bestaande abonnementen),
  rekeningen enkel met hun naam of gemaskeerd nummer. Claude krijgt de kansen met
  onderbouwing en de instructie niets zelf te herberekenen of te verzinnen; er worden nooit
  betalingen of overschrijvingen voorgesteld.

## Maatregelen Sprint 7 (cashflowvoorspelling)

- De voorspelling is **enkel lezen**: er worden nooit betalingen, overschrijvingen of
  leningen voorgesteld, ook niet aan Claude (instructie in `/mcp/cashflow-forecast`).
- Rekeningen verschijnen in de voorspelling, meldingen en MCP-antwoorden enkel met hun naam of
  de laatste 4 cijfers (`rekening …1234`), nooit met een (gemaskeerd) volledig nummer.
- Meldingen ("Saldo … dreigt onder … te zakken") bevatten enkel de rekeningnaam, de drempel,
  het laagste verwachte saldo en datums; geen verrichtingen of tegenpartijen.
- Verborgen rekeningen blijven buiten Claude; de drempel wijzigen komt in het auditlog als
  gewijzigd veld, zonder bedrag.
- De UI en Claude vermelden steeds dat het een prognose is vanaf het laatst geïmporteerde
  saldo, geen live saldo.

## Maatregelen Sprint 8 (gegevensbeheer, gezin)

- **Verwijderen** gebeurt enkel lokaal; niets gaat naar de bank. Een rekening verwijderen en
  alles wissen vragen opnieuw het **wachtwoord** (plus de tekst `ALLES WISSEN`); een fout
  wachtwoord geeft `403` en een auditregel `confirm_failed`. Een import ongedaan maken vraagt
  enkel een bevestiging (de gegevens komen terug door opnieuw te importeren).
- Alles wissen laat back-ups in `data/backups` en CSV's in `data/imports` bewust staan; de UI
  zegt dat expliciet zodat de gebruiker ze zelf kan verwijderen.
- Auditregels van deze acties bevatten enkel aantallen, nooit omschrijvingen of bedragen.
- **Export**: enkel voor een aangemelde gebruiker, `Cache-Control: no-store`, rekeningnummers
  gemaskeerd, en bescherming tegen formule-injectie (tekstcellen die met `= + - @`, tab of CR
  beginnen krijgen een `'`). De frontend-proxy laat daarvoor ook `Content-Disposition` door.
- **Gezin**: extra rekeningnummers van gezinsleden worden gevalideerd (mod 97) en enkel als
  HMAC + gemaskeerd bewaard, zoals rekeningen. Ze verschijnen nergens volledig, ook niet in
  het auditlog.
- MCP-tool `get_household_summary` geeft enkel namen van gezinsleden en aggregaten, geen
  rekeningnummers of verrichtingen; Claude krijgt de instructie neutraal te blijven en geen
  betalingen of overschrijvingen voor te stellen.
- CSV-import: een rij met meer gevulde kolommen dan de koptekst wordt nooit stil afgekapt.
  Een puntkomma zonder aanhalingstekens in één tekstveld (omschrijving, naam, mededeling) wordt
  hersteld als precies één plaats alle vaste kolommen (rekeningnummer, munt, datums, bedragen,
  BIC, gestructureerde mededeling) geldig maakt, met een waarschuwing per rij (zonder inhoud).
  Twijfel of meer dan 3 extra kolommen (bv. twee rijen aan elkaar) blijft een fout.
  KBC-exporten met kolommen zonder naam achteraan (in elke rij evenveel, bv. de export van
  2026 met 18 kolomnamen en 20 cellen per rij) worden aanvaard; die kolommen worden niet
  ingelezen en de import meldt dat in één waarschuwing.

## Maatregelen Sprint 9 (thuisserver)

Zie `docs/DEPLOY.md` voor de installatie op een Proxmox-VM achter Nginx Proxy Manager.

- **Niet op internet**: enkel thuisnetwerk of Tailscale, geen port forwarding. NPM beperkt
  bovendien met een Access List tot het LAN en `100.64.0.0/10`.
- **Enkel de frontend** mag buiten `127.0.0.1` luisteren (`FINANCEOS_FRONTEND_BIND`, een
  LAN-adres, niet `0.0.0.0`); database en backend blijven hard op `127.0.0.1`.
  Docker omzeilt ufw, dus poort 3000 wordt in de Proxmox-firewall beperkt tot het adres van
  NPM, of NPM bereikt de frontend via een gedeeld Docker-netwerk
  (`docker-compose.npm-network.yml`) zonder gepubliceerde LAN-poort.
- **HTTPS**: TLS eindigt in NPM (Force SSL, HSTS); `FINANCEOS_COOKIE_SECURE=true` zodat de
  sessiecookie nooit over http gaat. `./scripts/setup.sh --server <ip>` zet dit samen met
  `FINANCEOS_ENV=production`, waarmee `/docs`, `/redoc` en `/openapi.json` uit staan.
- **MCP over het netwerk**: de frontend-proxy geeft `Authorization` enkel door bij
  `GET /api/backend/mcp/*` en enkel in de vorm `Bearer fos_…`; dan gaat er geen sessiecookie
  mee. Voor alle andere routes wordt `Authorization` nog steeds weggegooid, dus een token geeft
  nooit toegang tot de gewone API (integratietest). De MCP-server weigert een niet-lokale URL
  zonder https.
- Het token wordt via ssh op de server aangemaakt en enkel op de Mac bewaard (rechten 600);
  de verbindingstest geeft het via stdin aan curl, niet als argument. De server-URL staat in
  `~/.financeos/api-url`, niet in de repository.
- Back-ups naar een NAS blijven versleuteld (AES-256-GCM); wachtwoordzin en
  `FINANCEOS_SECRET_KEY` horen in een wachtwoordbeheerder, niet op de NAS.

## Maatregelen Sprint 10 (omgevingen)

- Productie en test delen niets: aparte kloon, `.env`, secrets (`FINANCEOS_SECRET_KEY`,
  back-upwachtwoordzin), Docker-project, database en back-upmap. `setup.sh` weigert een map
  die al de andere omgeving is.
- In test komen enkel fictieve gegevens (`seed-demo`, voorbeeld-IBAN's, label "DEMO … (fictief)");
  de demo-import wordt geweigerd in productie en in een database met verrichtingen. Elke pagina
  toont in test een banner, zodat demodata nooit voor echte KBC-gegevens doorgaat.
- `GET /health` vermeldt de omgeving (geen gevoelige gegevens).
- `update.sh` maakt vóór elke update in productie en op de Mac een versleutelde back-up en
  stopt als dat mislukt; productie volgt enkel `main` of een tag.

## Maatregelen Sprint 11 (meerdere gezinnen)

**Scheiding tussen gezinnen gebeurt in de database**
- PostgreSQL Row Level Security met de rol `financeos_app`, die geen eigenaar is (`FORCE`).
- Het gezin komt uit de aangemelde sessie of het API-token, nooit uit een verzoekparameter.
- Het wordt per transactie gezet met `set_config('app.household_id', …, true)`.
- Zonder gezin geeft elke query 0 rijen.
- Een insert met het `household_id` van een ander gezin faalt (`WITH CHECK`).

**Privé-rekeningen**
- Een filter op ORM-niveau (`with_loader_criteria`) verbergt privé-rekeningen van anderen, met
  hun verrichtingen en terugkerende betalingen, in alle routes. Dat geldt ook voor totalen,
  exports en `/mcp`.
- Enkel het gezinsoverzicht (`/household/*`) en de import tellen ze mee, en dan enkel als
  totaal per gezinslid (`all_accounts()`).
- Privé zetten kan enkel de gebruiker van het gezinslid-eigenaar. Gezamenlijke rekeningen zijn
  altijd gedeeld.

**Rollen**
- `admin` (beheerder) mag:
  - alles wissen, een rekening verwijderen of een import ongedaan maken;
  - gezinsleden en verdeelinstellingen beheren;
  - uitnodigen, rollen wijzigen en gebruikers verwijderen.
- Een gezin houdt altijd minstens één beheerder.
- `member` (lid) mag lezen, importeren, categoriseren en budgetten beheren.

**Uitnodigingen**
- Een uitnodiging is een eenmalige link van 7 dagen. Enkel de SHA-256-hash wordt bewaard en het
  token wordt maar één keer getoond.
- Vóór het aanvaarden toont de pagina enkel de naam van het gezin en de rol.
- Het auditlog bevat geen tokens of namen.

**Scheduler en API-tokens**
- Controles en rapporten draaien per gezin, elk in een eigen sessie.
- Importmap, back-ups en de installatiemeldingen (back-up, sleutel) horen enkel bij het gezin
  van de beheerder (`FINANCEOS_OPERATOR_HOUSEHOLD`, standaard 1).
- API-tokens horen bij een gebruiker (`create-token --user`). Claude ziet nooit meer dan die
  gebruiker.

**Bewaking**
- `tests/test_tenancy.py` loopt over alle GET-routes en alle `/mcp`-routes en controleert dat
  gezin 2 niets van gezin 1 ziet.
- Het test ook RLS rechtstreeks in de database en de privé-rekeningen, rollen en uitnodigingen.

**Nog niet voor publieke toegang (Sprint 12)**
- Er is nog geen e-mailverificatie, 2FA of registratie.
- Gezinnen maak je enkel via de CLI (`create-household`).

## Maatregelen Sprint 12 (publieke dienst)

Standaard staat alles uit (`FINANCEOS_PUBLIC=false`, `FINANCEOS_BILLING=false`): een lokale
installatie verandert niet.

- **Registratie en herstel**: e-mailverificatie verplicht vóór aanmelden; antwoorden op
  registratie, herstel en opnieuw sturen zijn neutraal (geen accountopsporing). Eenmalige
  tokens (`auth_tokens`) als SHA-256-hash, met vervaldatum (verificatie 2 dagen, herstel 1 uur,
  2FA-stap 5 minuten) en maximaal 5 pogingen; een nieuw token maakt het vorige ongeldig.
  Wachtwoordherstel beëindigt alle sessies. Mails bevatten enkel een link, geen gegevens.
- **Tweestapsverificatie**: TOTP (RFC 6238) met venster ±30 s; elke code één keer
  (`totp_last_step`). Geheim versleuteld met AES-GCM (sleutel afgeleid van
  `FINANCEOS_SECRET_KEY`); 10 herstelcodes enkel als hash. Aanmelden in twee stappen: na het
  wachtwoord geen sessiecookie, enkel een kortlevende challenge. Uitschakelen vraagt wachtwoord
  én code. Verplicht voor beheerders in de publieke modus (`require_admin`).
- **Rate limiting per IP** op aanmelden, registreren, verificatie, herstel, 2FA en
  uitnodigingen (30 per 10 minuten), bovenop de vertraging per gebruikersnaam. Het IP komt uit
  `CF-Connecting-IP`/`X-Forwarded-For` enkel met `FINANCEOS_TRUST_FORWARDED=true`. In het
  geheugen van één backendproces (de standaardopstelling).
- **Betalingen**: FinanceOS ziet geen kaart- of rekeninggegevens van betalingen (afrekenpagina
  van Mollie). Mollie-webhooks zijn niet ondertekend; de backend vraagt daarom elke betaling
  opnieuw op bij Mollie met de API-sleutel en controleert gezin én klant-id. De webhook is de
  enige route zonder aanmelding die iets wijzigt; ze geeft geen informatie terug. Betalingen
  worden gelogd in `billing_events` (id, status, bedrag), met RLS.
- **Alleen-lezen** na het respijt (402), nooit automatisch wissen; lezen, exporteren en wissen
  blijven mogelijk (AVG).
- **HSTS** in productie (`max-age` 1 jaar, enkel over HTTPS van kracht). Publiek enkel via de
  Cloudflare Tunnel naar de frontend; backend en database blijven op 127.0.0.1. Aanbevolen:
  MCP-pad blokkeren in de Cloudflare-WAF.
- **Juridisch**: `/privacy` en `/voorwaarden` zijn sjablonen, zichtbaar gemarkeerd, met
  uitbater en contact uit `.env`. Laten nakijken vóór publieke ingebruikname.
- Secrets in `.env`: `FINANCEOS_SMTP_PASSWORD`, `FINANCEOS_MOLLIE_API_KEY` (nooit in Git).

## Sleutels en wachtwoordzinnen

| Geheim | Waar | Kwijt? |
|---|---|---|
| `FINANCEOS_SECRET_KEY` | `.env` + wachtwoordbeheerder | Bestaande rekeningen worden bij nieuwe imports niet meer herkend |
| `FINANCEOS_BACKUP_PASSPHRASE` | `.env` + wachtwoordbeheerder | Back-ups zijn onbruikbaar (geen achterdeur) |
| `POSTGRES_PASSWORD` | `.env` | Opnieuw instellen in PostgreSQL |
| MCP-token | `~/.financeos/mcp-token` | Intrekken en opnieuw aanmaken (`mcp-setup.sh`) |
