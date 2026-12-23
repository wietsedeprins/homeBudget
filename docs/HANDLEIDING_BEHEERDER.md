# FinanceOS – Technische handleiding voor de beheerder

Versie 1.7. Voor wie FinanceOS installeert, bijwerkt, back-upt en beveiligt. Voor het dagelijks
gebruik: zie de [handleiding voor gebruikers](HANDLEIDING_GEBRUIKER.md). Achtergrond en details:
[ARCHITECTURE](ARCHITECTURE.md), [DEPLOY](DEPLOY.md), [BACKUP](BACKUP.md),
[SECURITY](SECURITY.md), [API](API.md), [DATABASE](DATABASE.md).

## Inhoud

1. [Architectuur in het kort](#1-architectuur-in-het-kort)
2. [Omgevingen en mappen](#2-omgevingen-en-mappen)
3. [Installeren](#3-installeren)
4. [Configuratie (`.env`)](#4-configuratie-env)
5. [Gezinnen, gebruikers en rollen](#5-gezinnen-gebruikers-en-rollen)
6. [Imports](#6-imports)
7. [Achtergrondtaken](#7-achtergrondtaken)
8. [Back-ups en herstellen](#8-back-ups-en-herstellen)
9. [Bijwerken](#9-bijwerken)
10. [Claude (MCP)](#10-claude-mcp)
11. [Publieke dienst met abonnementen](#11-publieke-dienst-met-abonnementen)
12. [Opvolgen: status, logs en health checks](#12-opvolgen-status-logs-en-health-checks)
13. [Beveiliging](#13-beveiliging)
14. [Probleemoplossing](#14-probleemoplossing)
15. [CLI-referentie](#15-cli-referentie)
16. [Controlelijst](#16-controlelijst)

---

## 1. Architectuur in het kort

```
browser ─HTTPS─► Nginx Proxy Manager / Cloudflare Tunnel
                 └─► frontend (Next.js, :3000) ─/api/backend/*─► backend (FastAPI, :8000) ─► db (PostgreSQL 17)
Claude ─► MCP-server (op de Mac) ─HTTPS, enkel GET /mcp/*─┘
```

- Drie containers per omgeving (Docker Compose): `db`, `backend`, `frontend`.
- Enkel de **frontend** mag buiten `127.0.0.1` luisteren (`FINANCEOS_FRONTEND_BIND`). Backend en
  database binden altijd op `127.0.0.1`.
- De frontend praat met de backend via een interne proxy (`/api/backend/*`). Die controleert de
  oorsprong van wijzigende verzoeken en geeft geen `Authorization`-header door, behalve een
  MCP-token voor `GET /mcp/*`.
- De backend voert bij het starten zelf de databasemigraties uit (`alembic upgrade head`).
- **Gezinnen** (tenants) zijn gescheiden met PostgreSQL Row Level Security. De app gebruikt de
  rol `financeos_app`, die enkel de rijen van het eigen gezin ziet.
- **Read-only** tegenover de bank: geen bankkoppeling, geen betalingen. Bronnen zijn
  CSV-exports.

## 2. Omgevingen en mappen

| Omgeving | Waar | `FINANCEOS_ENV` | Compose-project | Poorten (host) |
|---|---|---|---|---|
| Mac (eigen gebruik) | je Mac | `development` | `financeos` (mapnaam) | 3000, 8000, 5432 op 127.0.0.1 |
| Productie | VM, bv. `~/stacks/financeos` | `production` | `financeos` | 3000 op het LAN-IP; 8000 en 5432 op 127.0.0.1 |
| Test | VM, bv. `~/stacks/financeos-test` | `test` | `financeos-test` | 3001 op het LAN-IP; 8001 en 5433 op 127.0.0.1 |

- Productie en test zijn **aparte klonen** met een eigen `.env`, eigen sleutels en een eigen
  database. Deel nooit `.env` of sleutels tussen beide.
- De test bevat enkel **fictieve demodata** en toont een gele banner. Echte KBC-exports horen
  daar niet.
- `FINANCEOS_ENV=production` schakelt `/docs` (API-documentatie) uit en weigert demodata.

Belangrijke mappen in een kloon:

| Pad | Inhoud | In Git? |
|---|---|---|
| `.env` | configuratie en secrets (rechten 600) | nooit |
| `data/imports/` | CSV's voor automatische import (standaard) | nooit |
| `data/backups/` | versleutelde back-ups (standaard) | nooit |
| `scripts/` | `setup.sh`, `update.sh`, `mcp-setup.sh`, `test.sh`, … | ja |
| `docs/` | documentatie | ja |

> **Projectnaam = database.** Het databasevolume heet `<project>_db-data`. Start je een kloon
> met een andere `COMPOSE_PROJECT_NAME` (of in een anders genoemde map zonder die variabele),
> dan krijg je een **lege** database. Je oude gegevens staan dan nog in het oude volume. Check
> met `docker compose ls` en `docker volume ls | grep db-data`.

## 3. Installeren

### 3.1 Mac (Apple Silicon)

Vereist: Docker Desktop, git, openssl. Voor Claude ook Node.js 22.

```bash
git clone https://github.com/wietsedeprins/homeBudget.git && cd homeBudget
./scripts/setup.sh
```

`setup.sh` maakt `.env` aan (of vult hem aan) met sterke secrets, maakt de datamappen en start de
stack. Open `http://127.0.0.1:3000` en maak de eerste gebruiker aan. Die wordt beheerder van
gezin 1.

### 3.2 Productie op de Proxmox-VM

Vereist: Debian/Ubuntu-VM met Docker Engine + Compose-plugin, git, openssl.

```bash
mkdir -p ~/stacks && cd ~/stacks
git clone https://github.com/wietsedeprins/homeBudget.git financeos && cd financeos
./scripts/setup.sh --server <LAN-IP-van-de-VM>
```

Dit zet `FINANCEOS_ENV=production`, `FINANCEOS_COOKIE_SECURE=true` en
`FINANCEOS_FRONTEND_BIND=<LAN-IP>`.

Koppel daarna Nginx Proxy Manager (NPM). Er zijn twee manieren:

- **Variant A, via het LAN-IP (aanbevolen):** in NPM Scheme `http`, Forward Hostname/IP
  `<LAN-IP>`, poort `3000` (test: `3001`).
- **Variant B, NPM als container op dezelfde VM:** zet in `.env`
  `COMPOSE_FILE=docker-compose.yml:docker-compose.npm-network.yml` en
  `FINANCEOS_PROXY_NETWORK=<netwerk van NPM>`. In NPM: Forward Hostname `financeos` (test:
  `financeos-test`), poort **`3000`**. De netwerknaam vind je met:
  ```bash
  docker ps --format '{{.Names}}  {{.Image}}  {{.Networks}}' | grep -i proxy
  ```

Laat poort 3000/3001 enkel toe vanaf NPM (Proxmox-firewall of ufw). Zie [DEPLOY](DEPLOY.md)
deel 3–6 voor certificaat, firewall en Tailscale.

### 3.3 Testomgeving

```bash
cd ~/stacks
git clone https://github.com/wietsedeprins/homeBudget.git financeos-test && cd financeos-test
./scripts/setup.sh --server <LAN-IP-van-de-VM> --test
```

Dit zet `COMPOSE_PROJECT_NAME=financeos-test`, `FINANCEOS_ENV=test`, poorten 3001/8001/5433 en
leest fictieve demodata in. Het script weigert een map die al productie is, en omgekeerd.

## 4. Configuratie (`.env`)

`.env` staat nooit in Git. Na een wijziging: `docker compose up -d`; de containers die
veranderen, worden opnieuw aangemaakt. Volledige lijst met uitleg: `.env.example`.

### Basis

| Variabele | Standaard | Betekenis |
|---|---|---|
| `FINANCEOS_ENV` | `development` | `development`, `test` of `production` |
| `FINANCEOS_SECRET_KEY` | (aangemaakt) | sleutel voor rekeningnummer-hashes, tokens en 2FA. **Nooit wijzigen** na de eerste import; bewaar ze in je wachtwoordbeheerder |
| `POSTGRES_PASSWORD` | (aangemaakt) | databasewachtwoord |
| `COMPOSE_PROJECT_NAME` | mapnaam | bepaalt het databasevolume |
| `FINANCEOS_FRONTEND_BIND` / `_PORT` | `127.0.0.1` / `3000` | waar de frontend luistert |
| `FINANCEOS_COOKIE_SECURE` | `false` | `true` achter HTTPS (server) |
| `FINANCEOS_SESSION_HOURS` | `12` | levensduur van een sessie |
| `FINANCEOS_OPERATOR_HOUSEHOLD` | `1` | gezin van de beheerder: importmap, back-ups, installatiemeldingen; betaalt nooit |
| `COMPOSE_FILE`, `FINANCEOS_PROXY_NETWORK`, `FINANCEOS_PROXY_ALIAS` | – | variant B (NPM-netwerk) |

### Imports en taken

| Variabele | Standaard | Betekenis |
|---|---|---|
| `FINANCEOS_IMPORT_PATH` | `./data/imports` | map op de host die de backend leest (alleen-lezen gekoppeld) |
| `FINANCEOS_AUTO_IMPORT` | `true` | nieuwe CSV's automatisch inlezen |
| `FINANCEOS_IMPORT_SCAN_MINUTES` | `5` | hoe vaak de importmap gescand wordt |
| `FINANCEOS_STALE_IMPORT_DAYS` | `14` | melding als de laatste import ouder is |
| `FINANCEOS_TIMEZONE` | `Europe/Brussels` | tijdzone van de planning |

### Back-ups

| Variabele | Standaard | Betekenis |
|---|---|---|
| `FINANCEOS_BACKUP_PATH` | `./data/backups` | map op de host (bv. de USB-schijf) |
| `FINANCEOS_BACKUP_PASSPHRASE` | (aangemaakt) | wachtwoordzin voor de versleuteling (AES-256-GCM), minstens 16 tekens. **Zonder deze zin is een back-up waardeloos** |
| `FINANCEOS_BACKUP_INTERVAL_HOURS` | `24` | elke hoeveel uur een back-up |
| `FINANCEOS_BACKUP_KEEP` | `14` | aantal bewaarde back-ups |
| `FINANCEOS_RESTORE_TEST_DAYS` | `7` | elke hoeveel dagen een automatische hersteltest |

### Publieke dienst (Sprint 12, standaard uit)

| Variabele | Standaard | Betekenis |
|---|---|---|
| `FINANCEOS_PUBLIC` | `false` | registratie open, e-mailverificatie en 2FA voor beheerders verplicht, rate limiting per IP |
| `FINANCEOS_PUBLIC_URL` | `http://127.0.0.1:3000` | publiek adres voor links in e-mails en de Mollie-webhook |
| `FINANCEOS_TRUST_FORWARDED` | `false` | IP van bezoekers uit `CF-Connecting-IP`/`X-Forwarded-For`; enkel als de frontend uitsluitend via proxy/tunnel bereikbaar is |
| `FINANCEOS_OPERATOR_NAME`, `FINANCEOS_CONTACT_EMAIL` | – | in privacyverklaring en voorwaarden |
| `FINANCEOS_MAIL_BACKEND` | `none` | `smtp`, `console` (enkel ontwikkeling) of `none` |
| `FINANCEOS_SMTP_HOST`, `_PORT`, `_USER`, `_PASSWORD`, `_STARTTLS`, `FINANCEOS_MAIL_FROM` | –, `587`, –, –, `true`, – | mailserver |
| `FINANCEOS_BILLING` | `false` | abonnementen, limieten, alleen-lezen |
| `FINANCEOS_MOLLIE_API_KEY` | – | `test_…` of `live_…` |
| `FINANCEOS_TRIAL_DAYS` / `FINANCEOS_GRACE_DAYS` | `30` / `7` | proefperiode / respijt voor alleen-lezen |

## 5. Gezinnen, gebruikers en rollen

- **Gezin 1** ("Mijn gezin") is het gezin van de beheerder van de installatie. Bestaande
  gegevens van vóór versie 1.6 staan daar.
- **Rollen:**
  - `admin` (beheerder van het gezin): uitnodigen, rollen, gegevens wissen, plan kiezen.
  - `member`: lezen en bijhouden.
- **Gebruiker toevoegen aan je gezin:** in de webinterface bij Gezin → "Iemand uitnodigen"
  (link 7 dagen geldig, één keer bruikbaar).
- **Nieuw, apart gezin** (ziet niets van de andere):
  ```bash
  docker compose exec -it backend python -m app.cli create-household "Gezin Peeters" an
  docker compose exec backend python -m app.cli list-households
  ```
- **Wachtwoord resetten** (bv. zonder mailserver):
  ```bash
  docker compose exec -it backend python -m app.cli set-password <gebruiker>
  ```
  Voor een gebruiker van een ander gezin: `--household <id>` vóór het commando.
- **Privé-rekeningen:** een gebruiker kan een eigen rekening privé zetten. Andere gebruikers zien
  dan enkel totalen.

## 6. Imports

- **Webinterface** (pagina Import): elke gebruiker importeert voor het eigen gezin.
- **Importmap** (`FINANCEOS_IMPORT_PATH`): bestanden worden automatisch ingelezen in het gezin
  van de beheerder (`FINANCEOS_OPERATOR_HOUSEHOLD`), elk bestand één keer.
- **CLI:**
  ```bash
  docker compose exec backend python -m app.cli import /data/imports/<bestand>.csv
  docker compose exec backend python -m app.cli scan-imports
  docker compose exec backend python -m app.cli process     # categorieën en reeksen herberekenen
  ```
- Imports zijn **alles of niets** en worden geregistreerd (bestandsnaam, periode, aantallen,
  fouten). Foutmeldingen bevatten nooit celwaarden, bedragen of rekeningnummers.
- Deduplicatie gebeurt op de bankreferentie of op een vingerafdruk van datum, bedrag,
  omschrijving en tegenpartij. Overlappende exports zijn veilig.
- Volledige rekeningnummers bestaan enkel in het geheugen tijdens het inlezen. Bewaard worden
  een HMAC (met `FINANCEOS_SECRET_KEY`) en een gemaskeerde vorm.
- Verwijder CSV's uit de importmap zelf als je ze niet meer nodig hebt.

## 7. Achtergrondtaken

De backend plant taken zelf, zolang hij draait. Gemiste taken worden bij het opstarten
ingehaald. Er zijn geen vaste kloktijden; de planning kijkt naar de laatste geslaagde run.

| Taak | Wanneer |
|---|---|
| Importmap scannen | elke `FINANCEOS_IMPORT_SCAN_MINUTES` minuten |
| Dagelijkse controles (budgetten, prijswijzigingen, cashflow, besparingen, oude import, abonnement) | dagelijks, per gezin |
| Maandrapport | zodra een maand volledig geïmporteerd is |
| Back-up | elke `FINANCEOS_BACKUP_INTERVAL_HOURS` uur |
| Hersteltest | elke `FINANCEOS_RESTORE_TEST_DAYS` dagen |

Alle runs staan op de pagina **Systeem** (tabel `job_runs`). Alles nu uitvoeren:

```bash
docker compose exec backend python -m app.cli maintenance
```

## 8. Back-ups en herstellen

### 8.1 Hoe het werkt

- `pg_dump` van de volledige database (alle gezinnen), versleuteld met AES-256-GCM (sleutel uit
  `FINANCEOS_BACKUP_PASSPHRASE`). Bestanden `*.fosbak` in `FINANCEOS_BACKUP_PATH`.
- Standaard 14 bewaard. Wekelijks automatisch teruggezet in een tijdelijke database
  (hersteltest), met de status op **Systeem**.
- Mislukt een back-up, of is er geen wachtwoordzin ingesteld, dan verschijnt een melding.

**Bewaar in je wachtwoordbeheerder, niet naast de back-ups:** `FINANCEOS_BACKUP_PASSPHRASE` en
`FINANCEOS_SECRET_KEY`. Zonder de eerste kun je niets openen. Zonder de tweede herkent FinanceOS
na een herstel je rekeningen niet meer bij een nieuwe import.

### 8.2 Back-ups naar een USB-schijf aan Proxmox

Samenvatting (volledig in [DEPLOY](DEPLOY.md) deel 10b):

1. **Op de Proxmox-host:** geef de schijf als disk door aan de VM:
   ```bash
   qm set <VMID> -scsi1 /dev/disk/by-id/usb-<schijf>,backup=0
   ```
2. **In de VM:**
   - Formatteer, enkel als de schijf leeg mag zijn:
     ```bash
     sudo mkfs.ext4 -L financeos-backup /dev/sdX1
     ```
   - Koppel via `/etc/fstab` met label en `nofail`:
     ```
     LABEL=financeos-backup /mnt/usb-backup ext4 defaults,nofail,x-systemd.device-timeout=10s 0 2
     ```
   - Maak de map pas aan als `mountpoint /mnt/usb-backup` bevestigt dat de schijf gekoppeld is:
     ```bash
     sudo mkdir -p /mnt/usb-backup/financeos/productie
     sudo chown 10001:10001 /mnt/usb-backup/financeos/productie
     ```
3. **In `.env` van productie:**
   ```dotenv
   FINANCEOS_BACKUP_PATH=/mnt/usb-backup/financeos/productie
   ```
   Daarna:
   ```bash
   docker compose up -d
   ```
4. **Test:**
   ```bash
   docker compose exec backend python -m app.cli backup
   docker compose exec backend python -m app.cli restore-test
   ```

Houd een tweede kopie buiten huis (3-2-1-regel), bv. door de USB-map periodiek naar een NAS of
cloudopslag te kopiëren. De bestanden zijn al versleuteld.

### 8.3 Herstellen

Enkel via de CLI, nooit via de webinterface:

```bash
docker compose exec -it backend python -m app.cli restore /data/backups/<bestand>.fosbak
docker compose restart backend
```

Het herstel zet de back-up eerst terug in een nieuwe database en controleert die. Na de
bevestiging `HERSTEL` hernoemt het de huidige database naar `<db>_voor_herstel` en neemt de
herstelde database haar plaats in. Verwijder `<db>_voor_herstel` pas als alles klopt.

Verhuizen naar een nieuwe machine: zie [BACKUP](BACKUP.md), "Nieuwe Mac". Op een server werkt
het hetzelfde.

### 8.4 VM-back-ups van Proxmox

vzdump-back-ups van de hele VM zijn een extra laag, geen vervanging: ze bevatten ook de
`.env` met alle secrets. Bewaar ze dus even veilig.

## 9. Bijwerken

Volgorde: **test → productie → Mac.**

```bash
cd ~/stacks/financeos-test && ./scripts/update.sh           # of: ./scripts/update.sh <branch>
cd ~/stacks/financeos && ./scripts/update.sh                # enkel main
```

`update.sh`:

1. maakt een back-up (niet in de test);
2. haalt de code op (`git pull --ff-only`). Productie weigert een werkbranch;
3. controleert het NPM-netwerk (variant B);
4. herbouwt en start de stack (`docker compose up -d --build --wait`);
5. laat de migraties automatisch lopen.

**Een kloon zonder `update.sh`** (van vóór versie 1.5) werk je eenmalig manueel bij:

1. Controleer de projectnaam (§2):
   ```bash
   docker compose ls
   ```
2. Maak een back-up:
   ```bash
   docker compose exec backend python -m app.cli backup
   ```
3. Haal de code op en herbouw:
   ```bash
   git pull --ff-only origin main
   docker compose up -d --build --wait
   ```

Daarna staat `update.sh` er wel.

Controle na elke update: `docker compose ps` (drie keer "healthy") en de pagina Systeem.

## 10. Claude (MCP)

- De MCP-server draait **op de Mac** en praat enkel met de backend-API, met een token dat
  enkel `GET /mcp/*` mag. Er is geen SQL-toegang, er zijn geen schrijfacties en de
  data is geminimaliseerd: totalen, gemaskeerde rekeningen, geen mededelingen.
- Lokaal:
  ```bash
  ./scripts/mcp-setup.sh
  ```
- Naar de server:
  ```bash
  FINANCEOS_REMOTE_DIR=~/stacks/financeos ./scripts/mcp-setup.sh --remote https://<adres> <gebruiker>@<server>
  ```
- Tokens beheren:
  ```bash
  docker compose exec backend python -m app.cli list-tokens
  docker compose exec backend python -m app.cli revoke-token <naam>
  docker compose exec backend python -m app.cli --household 2 create-token claude-an --user an
  ```
  Een token ziet precies wat zijn gebruiker ziet, dus geen privé-rekeningen van anderen.

## 11. Publieke dienst met abonnementen

Optioneel. Volledige stappen: [DEPLOY](DEPLOY.md) deel 13.

1. Zet eerst **tweestapsverificatie** aan voor elke beheerder van gezin 1 (Account). In de
   publieke modus weigert FinanceOS beheeracties voor beheerders zonder 2FA.
2. Maak een **Cloudflare Tunnel** naar de frontend van **productie** (nooit backend of db; de test
   blijft intern). Blokkeer `/api/backend/mcp` in de WAF.
3. Vul `.env` aan: `FINANCEOS_PUBLIC=true`, `FINANCEOS_PUBLIC_URL`,
   `FINANCEOS_TRUST_FORWARDED=true`, SMTP, `FINANCEOS_BILLING=true`, Mollie-**test**sleutel,
   uitbater en contact.
4. Test registratie, e-mail, 2FA en een Mollie-testbetaling. Zet daarna de live-sleutel.
5. Laat `/privacy` en `/voorwaarden` (sjablonen) nakijken. Regel ondernemingsnummer, facturatie,
   verwerkersovereenkomst en DPIA.

Plannen aanpassen (geldt voor nieuwe betalingen):

```bash
docker compose exec db psql -U financeos -d financeos -c "UPDATE plans SET price_month = 4.00 WHERE code = 'basis';"
```

Gedrag:

- **Proef** bij registratie.
- **Mollie:** eerste betaling, daarna een maandabonnement. De webhook wordt altijd geverifieerd
  door de betaling bij Mollie op te vragen.
- **Limieten:** op gebruikers en rekeningen.
- **Na de periode + respijt:** het gezin wordt alleen-lezen (HTTP 402). Exporteren en wissen
  blijven kunnen; er wordt nooit automatisch gewist.
- **Gezin 1 en CLI-gezinnen** betalen nooit.

## 12. Opvolgen: status, logs en health checks

```bash
docker compose ps                                    # status van de containers
docker compose logs --tail=100 backend               # logs (geen IBAN's of verrichtingen)
curl -fsS http://127.0.0.1:8000/health               # liveness + omgeving (test: 8001)
curl -fsS http://127.0.0.1:8000/health/ready         # database + migratierevisie
curl -fsS http://<LAN-IP>:3000/api/health            # frontend
```

- De pagina **Systeem** toont de laatste import, back-up, hersteltest en taken.
- Meldingen over de installatie (back-up mislukt, geen wachtwoordzin, …) komen bij de
  beheerders van gezin 1.
- Monitoring van buitenaf, bv. Uptime Kuma: laat het `/api/health` van de frontend opvolgen.

## 13. Beveiliging

- Geen KBC-inloggegevens, geen browserautomatisatie, geen betalingen.
- Secrets enkel in `.env` (rechten 600), nooit in Git. Rotatie van `FINANCEOS_SECRET_KEY` is
  niet voorzien: een nieuwe sleutel maakt bestaande rekeningen onherkenbaar.
- Database en backend enkel op `127.0.0.1`. De frontend enkel bereikbaar vanaf NPM of de
  tunnel.
- Wachtwoorden worden gehasht (minstens 12 tekens). Er is een vertraging na mislukte
  aanmeldingen per gebruikersnaam; in de publieke modus ook een rate limit per IP.
- Sessiecookie: HttpOnly, SameSite=Strict en Secure op de server. CSRF-controle in de proxy.
- Headers: CSP, X-Frame-Options, nosniff, Referrer-Policy en, in productie, HSTS.
- Logs en meldingen bevatten geen volledige rekeningnummers en geen individuele verrichtingen.
  Onverwachte fouten worden enkel met hun type gelogd.
- RLS scheidt gezinnen in de database zelf, ook bij een programmeerfout in de app.
- Houd de VM bij (`apt upgrade`), Docker ook, en volg `docs/SECURITY.md` bij elke nieuwe versie.

## 14. Probleemoplossing

| Symptoom | Oorzaak en oplossing |
|---|---|
| **502 Bad Gateway** van NPM | NPM bereikt het doel niet. Bekijk de log met `docker exec npm sh -c 'tail -n 20 /data/logs/proxy-host-*_error.log'`. Bij "could not be resolved" is de hostnaam fout. Gebruik dan `<LAN-IP>`:3000/3001, of bij variant B de alias `financeos`/`financeos-test` met poort **3000**. Containernamen eindigen op `-1` (`docker ps --format '{{.Names}}'`). Test vanuit NPM met `docker exec npm curl -sS http://<LAN-IP>:3001/api/health` |
| `network … declared as external, but could not be found` | `FINANCEOS_PROXY_NETWORK` klopt niet. Zoek de echte naam (§3.2) of verwijder `COMPOSE_FILE` voor variant A. `setup.sh`/`update.sh` melden dit vooraf |
| Backend "unhealthy" | Bekijk `docker compose logs backend`. Vaak gaat het om een migratie, het databasewachtwoord of `FINANCEOS_SECRET_KEY` |
| Na een update geen gegevens meer | Andere projectnaam, dus een nieuw leeg volume (§2). Zet de oude `COMPOSE_PROJECT_NAME` terug en start opnieuw |
| "FINANCEOS_SECRET_KEY is niet ingesteld maar er bestaat al een database" | Zet de oorspronkelijke sleutel uit je wachtwoordbeheerder terug in `.env` |
| Back-up mislukt: map niet schrijfbaar | De backend draait als uid 10001: `sudo chown 10001:10001 <map>`. Controleer met `mountpoint` dat de USB-schijf gekoppeld is |
| `mount: … Structure needs cleaning` | Het bestandssysteem is beschadigd. Is de schijf leeg: opnieuw formatteren. Staan er gegevens op: `sudo e2fsck -f /dev/sdX1`. Controleer `dmesg` op I/O-fouten |
| Import geweigerd | Lees de fout per rij. Exporteer opnieuw uit KBC Touch en open het bestand niet eerst in Excel |
| Gebruiker kan niet aanmelden ("bevestig eerst je e-mailadres") | Publieke modus. Laat de link opnieuw sturen, of reset het wachtwoord (de herstellink bevestigt ook het adres) |
| Beheerder krijgt 403 "Stel eerst tweestapsverificatie in" | Publieke modus: 2FA instellen bij Account |
| Gebruiker kwijt 2FA en herstelcodes | Er is nog geen CLI-commando om 2FA te resetten. Doe het in de database, na verificatie van de persoon: `docker compose exec db psql -U financeos -d financeos -c "UPDATE users SET totp_secret=NULL, totp_enabled_at=NULL, totp_last_step=NULL, recovery_codes=NULL WHERE username='<naam>';"` |
| Mollie-betaling blijft "open" | De webhook moet publiek bereikbaar zijn (`FINANCEOS_PUBLIC_URL` + `/api/backend/billing/webhook/mollie`) en mag niet geblokkeerd worden door de WAF |

## 15. CLI-referentie

Altijd vanuit de map van de omgeving:
`docker compose exec [-it] backend python -m app.cli [--household <id>] <commando>`.

| Commando | Doel |
|---|---|
| `import <bestand…>` | bestanden importeren |
| `scan-imports` | importmap nu scannen |
| `process` | categorieën en terugkerende betalingen herberekenen |
| `set-password <gebruiker>` | gebruiker aanmaken of wachtwoord resetten |
| `create-household "<naam>" <beheerder>` | nieuw gezin met beheerder |
| `list-households` | gezinnen tonen |
| `create-token <naam> [--user <gebruiker>]` | MCP-token (enkel lezen) |
| `list-tokens` / `revoke-token <naam>` | tokens tonen / intrekken |
| `backup` | nu een back-up maken |
| `restore-test` | laatste back-up testen |
| `restore <bestand> [--yes]` | back-up terugzetten (vervangt de database) |
| `maintenance` | alle geplande taken nu uitvoeren |
| `report <JJJJ-MM>` | maandrapport opslaan of vernieuwen |
| `seed-demo` | fictieve demodata (enkel test, lege database) |

## 16. Controlelijst

- [ ] Productie en test in aparte klonen, elk met een eigen `.env` (rechten 600).
- [ ] `FINANCEOS_SECRET_KEY` en `FINANCEOS_BACKUP_PASSPHRASE` van productie in je
      wachtwoordbeheerder.
- [ ] Back-ups naar de USB-schijf; hersteltest groen op **Systeem**; een tweede kopie buiten huis.
- [ ] NPM: geldig certificaat, Force SSL, Access List; poorten 3000/3001 enkel vanaf NPM.
- [ ] Geen port forwarding. Publiek enkel via de Cloudflare Tunnel, en enkel als je deel 11
      volgde.
- [ ] Tweestapsverificatie voor alle beheerders.
- [ ] Bijwerken in de volgorde test → productie → Mac, met `update.sh`.
- [ ] Uptime-monitoring op `/api/health`.
