# FinanceOS op een thuisserver (Proxmox-VM + Nginx Proxy Manager)

**Drie omgevingen, één codebase:**

| Omgeving | Waar | Map | Adres | Gegevens |
|---|---|---|---|---|
| Mac (bestaand) | je Mac | je huidige kloon | `http://127.0.0.1:3000` | je eigen KBC-gegevens, blijft zoals hij is |
| Productie | Proxmox-VM | `~/financeos` | `https://financeos.<jouwdomein>` → poort 3000 | echte gegevens |
| Test | dezelfde VM | `~/financeos-test` | `https://financeos-test.<jouwdomein>` → poort 3001 | enkel fictieve demogegevens |

Elke omgeving heeft een eigen `.env`, eigen secrets, een eigen database (Docker-project
`financeos` of `financeos-test`) en eigen back-ups; ze delen nooit gegevens. Bijwerken gaat
overal met `./scripts/update.sh` (stap 11): eerst in test, daarna productie en je Mac.

Deze handleiding zet FinanceOS op een **Docker-VM in Proxmox**, bereikbaar **enkel op het
thuisnetwerk of via Tailscale**, achter een bestaande **Nginx Proxy Manager** (NPM) die HTTPS
verzorgt. Claude op je Mac praat via HTTPS met de MCP-leesroutes.

FinanceOS blijft een lokale toepassing: **zet niets open naar internet** (geen port forwarding
op je router). De saldi blijven "laatst geïmporteerd", niet live.

```
 Mac / gsm (LAN of Tailscale)
        │ https://financeos.<jouwdomein>
        ▼
 Nginx Proxy Manager (TLS) ──http──▶ VM: frontend :3000 ──▶ backend :8000 (127.0.0.1)
                                                        └─▶ PostgreSQL :5432 (127.0.0.1)
```

Enkel de frontend is bereikbaar voor NPM; database en backend luisteren altijd op `127.0.0.1`
van de VM. Alles gaat via de frontend-proxy (`/api/backend/*`), die de sessiecookie
doorgeeft en het MCP-token **enkel** voor `GET /api/backend/mcp/*`.

## 1. De VM voorbereiden

Een Debian 12/13- of Ubuntu 24.04-VM met Docker Engine en de compose-plugin
(2 vCPU, 2–4 GB RAM, 20 GB schijf volstaat). De images zijn multi-arch, dus amd64 werkt.

```bash
sudo apt update && sudo apt install -y git openssl ca-certificates
docker compose version          # moet v2 tonen
sudo usermod -aG docker "$USER" # daarna opnieuw aanmelden
```

Geef de VM een **vast IP-adres** (DHCP-reservatie op je router), bv. `192.168.1.20`.
Hieronder heet het adres van NPM `192.168.1.10`.

## 2. Installeren

```bash
cd ~
git clone https://github.com/wietsedeprins/homeBudget.git financeos
cd financeos
```

(Is de repository privé, gebruik dan een *deploy key* (enkel lezen) of `gh auth login` op de VM.)

**Wil je je gegevens van de Mac ook op de server?** (optioneel; je Mac blijft gewoon werken) Kopieer dan *eerst* `FINANCEOS_SECRET_KEY` en
`FINANCEOS_BACKUP_PASSPHRASE` uit de `.env` van je Mac naar een nieuwe `.env` op de server
(`cp .env.example .env`, waarden invullen, `chmod 600 .env`). Met een andere sleutel worden je
rekeningen niet meer herkend en kan de back-up niet worden teruggezet. Zie stap 7.

Kies hoe NPM de frontend bereikt:

**A. NPM draait op een andere VM/LXC** (meest voorkomend):

```bash
./scripts/setup.sh --server 192.168.1.20
```

Dit zet in `.env`: `FINANCEOS_ENV=production` (geen `/docs`), `FINANCEOS_COOKIE_SECURE=true`
(sessiecookie enkel over HTTPS) en `FINANCEOS_FRONTEND_BIND=192.168.1.20`; de overige secrets
worden aangemaakt zoals op de Mac. Daarna bouwt en start de stack.

**B. NPM draait als container op deze zelfde Docker-VM:** laat de frontend op `127.0.0.1` en
hang hem in het Docker-netwerk van NPM:

```bash
docker network ls                       # zoek het netwerk van NPM, bv. npm_default
cp .env.example .env && chmod 600 .env  # (of je .env van de Mac, zie hierboven)
cat >> .env <<'ENV'
FINANCEOS_ENV=production
FINANCEOS_COOKIE_SECURE=true
COMPOSE_FILE=docker-compose.yml:docker-compose.npm-network.yml
FINANCEOS_PROXY_NETWORK=npm_default
ENV
./scripts/setup.sh
```

In NPM gebruik je dan als doel `financeos`, poort `3000` (test: `financeos-test`, zie 2b).

Controle op de VM:

```bash
docker compose ps                         # alle drie "healthy"
curl -fsS http://127.0.0.1:8000/health/ready
```

## 2b. Testomgeving op dezelfde VM

Een **aparte kloon** in `~/financeos-test`, met een eigen `.env`. Gebruik er nooit de
`.env` of sleutels van productie.

```bash
cd ~
git clone https://github.com/wietsedeprins/homeBudget.git financeos-test
cd financeos-test
./scripts/setup.sh --server 192.168.1.20 --test
```

Dit zet `COMPOSE_PROJECT_NAME=financeos-test`, `FINANCEOS_ENV=test`, poorten 3001 (frontend),
8001 (backend, enkel 127.0.0.1) en 5433 (database, enkel 127.0.0.1), maakt nieuwe secrets aan
en leest **fictieve demogegevens** in ("DEMO zichtrekening (fictief)", 12 maanden). Elke
pagina toont een gele banner "Testomgeving – fictieve demogegevens". Echte KBC-exports horen
hier niet. Nog eens demodata nodig? Wis alles op de pagina Gegevens en voer
`docker compose exec backend python -m app.cli seed-demo` uit (geweigerd in productie of in
een database die al verrichtingen bevat).

Bij variant B (NPM op dezelfde VM) voeg je in `.env` van de test ook
`COMPOSE_FILE=docker-compose.yml:docker-compose.npm-network.yml`,
`FINANCEOS_PROXY_NETWORK=npm_default` en `FINANCEOS_PROXY_ALIAS=financeos-test` toe; het
script weigert een map die al productie is (en omgekeerd).

Een branch uitproberen vóór productie: `./scripts/update.sh <branch>` in `~/financeos-test`.

## 3. Een naam en een certificaat

Kies een naam die enkel thuis bestaat, bv. `financeos.<jouwdomein>` (vermijd `.local`).

- **DNS thuis:** maak in je router, Pi-hole of AdGuard records
  `financeos.<jouwdomein>` en `financeos-test.<jouwdomein>` → `192.168.1.10` (het adres van NPM).
- **Certificaat (aanbevolen):** heb je een eigen domein, vraag dan in NPM een Let's Encrypt-
  certificaat aan met een **DNS-challenge** (bv. Cloudflare-API-token). Zo heb je een geldig
  certificaat zonder iets naar internet open te zetten, en vertrouwen browser én de
  MCP-server (Node.js) het zonder extra stappen.
- **Zonder domein:** een eigen (zelfondertekend) certificaat kan, maar dan moet je het op elk
  toestel vertrouwen: op de Mac in Sleutelhangertoegang ("Altijd vertrouwen") én voor Claude
  via `NODE_EXTRA_CA_CERTS` (zie stap 8).

## 4. Proxy host in Nginx Proxy Manager

*Hosts → Proxy Hosts → Add Proxy Host*:

| Veld | Waarde |
|---|---|
| Domain Names | `financeos.<jouwdomein>` |
| Scheme | `http` |
| Forward Hostname / IP | `192.168.1.20` (variant B: `financeos`) |
| Forward Port | `3000` |
| Block Common Exploits | aan |
| Websockets Support | niet nodig |
| Access List | aanbevolen: enkel je LAN (bv. `192.168.1.0/24`) en Tailscale (`100.64.0.0/10`) |

Tab **SSL**: het certificaat uit stap 3, **Force SSL** aan, **HTTP/2** aan, **HSTS** aan.

Maak een tweede proxy host voor de test: `financeos-test.<jouwdomein>` → `192.168.1.20`,
poort `3001` (variant B: `financeos-test`, poort `3000`), met dezelfde instellingen. Een
wildcardcertificaat `*.<jouwdomein>` via de DNS-challenge dekt beide.

Open daarna `https://financeos.<jouwdomein>` en meld je aan (of maak het eerste account aan).
Gebruik **altijd** het https-adres: met `FINANCEOS_COOKIE_SECURE=true` werkt aanmelden over
`http://192.168.1.20:3000` bewust niet.

## 5. Firewall: poorten 3000/3001 enkel voor NPM

Docker zet gepubliceerde poorten rechtstreeks in iptables en **omzeilt ufw**. Filter daarom in
**Proxmox** (VM → Firewall), dat vóór de VM werkt:

1. *Firewall → Options*: Firewall **Yes**, Input Policy **DROP**; zet bij de netwerkkaart van
   de VM ook `firewall=1` aan (Hardware → Network Device).
2. Regels (*Firewall → Add*), van boven naar onder:
   - IN, ACCEPT, Source `192.168.1.10`, Protocol tcp, Dest. port `3000,3001` (NPM → frontends);
   - IN, ACCEPT, Source `192.168.1.0/24`, Protocol tcp, Dest. port `22` (ssh vanaf het LAN);
   - IN, ACCEPT, Protocol icmp (optioneel).
3. Zet de firewall ook aan op datacenter- en node-niveau (*Datacenter → Firewall → Options*),
   anders worden VM-regels niet toegepast. Zorg dat je eigen beheer-toegang (8006, 22) er op
   datacenterniveau doorheen mag voordat je dat doet.

Bij variant B (NPM op dezelfde VM) is poort 3000 niet gepubliceerd buiten `127.0.0.1`; open
dan de poorten van NPM zelf (443, en 81 enkel vanaf je LAN).

Controle vanaf een ander toestel dan NPM: `curl -m 3 http://192.168.1.20:3000` moet falen.

## 6. Tailscale (onderweg)

Je hoeft Tailscale niet op de FinanceOS-VM te zetten. Twee eenvoudige opties:

- **Subnet router:** een toestel in je LAN (bv. de NPM-host of een kleine LXC) adverteert je
  thuisnetwerk: `tailscale up --advertise-routes=192.168.1.0/24`, en keur de route goed in de
  Tailscale-beheerconsole.
- **DNS:** voeg in de beheerconsole bij *DNS → Nameservers → Split DNS* je thuis-DNS-server
  (bv. Pi-hole) toe voor `<jouwdomein>`, zodat `financeos.<jouwdomein>` ook onderweg naar
  `192.168.1.10` wijst.

Laat de Access List in NPM `100.64.0.0/10` toe als NPM het verkeer van de subnet router als
Tailscale-adres ziet (bij een subnet router met SNAT zie je meestal het LAN-adres van die router).

## 7. (Optioneel) gegevens van de Mac overzetten

Op de **Mac** (de stack draait nog):

```bash
docker compose exec backend python -m app.cli backup
ls -t data/backups | head -1                 # de nieuwste .fosbak
scp data/backups/<bestand>.fosbak <gebruiker>@192.168.1.20:financeos/data/backups/
```

(Staan de back-ups van de server elders, kopieer dan naar die map: `FINANCEOS_BACKUP_PATH`.)

Op de **server** (met dezelfde `FINANCEOS_SECRET_KEY` en `FINANCEOS_BACKUP_PASSPHRASE`):

```bash
docker compose exec -it backend python -m app.cli restore /data/backups/<bestand>.fosbak
docker compose restart backend
```

Typ `HERSTEL` als erom gevraagd wordt. Je account, rekeningen, regels en importgeschiedenis
komen mee. Je Mac kun je daarna gewoon blijven gebruiken (of stoppen met `docker compose down`;
het volume pas verwijderen als je zeker bent). Let op: beide zijn dan aparte kopieën; nieuwe
imports komen enkel in de omgeving waar je ze inleest. Zie ook `docs/BACKUP.md`.

## 8. Claude op je Mac

De MCP-server blijft op je Mac draaien en praat via HTTPS met
`https://financeos.<jouwdomein>/api/backend` (enkel de read-only `/mcp`-routes). Het token
wordt via ssh op de server aangemaakt en enkel op je Mac bewaard (`~/.financeos/mcp-token`,
rechten 600); de URL komt in `~/.financeos/api-url`.

```bash
# op de Mac, in je kloon van de repository; ssh-toegang tot de VM nodig
./scripts/mcp-setup.sh --remote https://financeos.<jouwdomein> <gebruiker>@192.168.1.20
```

Kwam je database van de Mac, dan bestaat het token `claude` al; trek het eerst in op de
server (`docker compose exec backend python -m app.cli revoke-token claude`) of geef een
andere naam als laatste argument. Staat productie op de server niet in `~/financeos`,
zet dan `FINANCEOS_REMOTE_DIR`.

Daarna werkt `.mcp.json` (Claude Code) zonder aanpassing. Voor Claude Desktop: zie
`docs/API.md`; `FINANCEOS_API_URL` hoeft niet in de config als `~/.financeos/api-url` bestaat.

**Zelfondertekend certificaat:** voeg aan de `env` van de MCP-server toe:
`"NODE_EXTRA_CA_CERTS": "/Users/<jij>/.financeos/ca.pem"` (het CA-certificaat, geen sleutel).

Terug naar de lokale backend: `./scripts/mcp-setup.sh` (zonder `--remote`) verwijdert
`~/.financeos/api-url`.

## 9. KBC-exports inlezen

- **Via de webinterface** (pagina Import): het eenvoudigst, ook vanaf je gsm via Tailscale.
- **Gedeelde map:** zet `FINANCEOS_IMPORT_PATH` in `.env` op een map die je bv. via SMB
  vult; nieuwe CSV's worden automatisch ingelezen (`FINANCEOS_AUTO_IMPORT`). De backend leest
  die map enkel (read-only mount).

## 10. Back-ups naar je NAS

De VM-back-up van Proxmox (vzdump) is handig, maar geen vervanging: kopieer de versleutelde
FinanceOS-back-ups ook naar een andere schijf. Koppel een NAS-share op de VM, bv. NFS:

```bash
sudo apt install -y nfs-common
sudo mkdir -p /mnt/nas/financeos/backups
echo 'nas.thuis:/volume1/financeos /mnt/nas/financeos nfs defaults,_netdev,nofail 0 0' | sudo tee -a /etc/fstab
sudo mount -a
sudo chown 10001:10001 /mnt/nas/financeos/backups   # gebruiker van de backend-container
```

Zet in `.env` `FINANCEOS_BACKUP_PATH=/mnt/nas/financeos/backups` en herstart:
`docker compose up -d`. Controleer op de pagina **Systeem** dat de volgende back-up en de
hersteltest slagen. De bestanden zijn al versleuteld (AES-256-GCM); bewaar de wachtwoordzin
en `FINANCEOS_SECRET_KEY` in je wachtwoordbeheerder, niet op de NAS.

## 11. Bijwerken (test → productie → Mac)

Nieuwe versies volgen altijd dezelfde volgorde. `./scripts/update.sh` weigert bij lokale
wijzigingen, maakt eerst een versleutelde back-up (niet in test), haalt de code op, bouwt en
start opnieuw (migraties lopen automatisch) en controleert de health.

```bash
# 1. test (op de VM): een nieuwe branch of gewoon main
cd ~/financeos-test && ./scripts/update.sh            # of: ./scripts/update.sh <branch>
# → controleer https://financeos-test.<jouwdomein>

# 2. productie (op de VM), enkel main of een tag
cd ~/financeos && ./scripts/update.sh

# 3. je Mac (je eigen gegevens)
cd <kloon op je Mac> && ./scripts/update.sh
```

Productie weigert een werkbranch: probeer die eerst in test. Gaat er iets mis, dan staat de
back-up van net vóór de update in de back-upmap (`docs/BACKUP.md`, "Herstellen").

## 12. Een tweede gezin of extra gebruikers (Sprint 11)

Na de update naar versie 1.6 staan al je gegevens in gezin 1 ("Mijn gezin") en ben jij
beheerder. Er verandert niets aan wat je ziet.

- **Je partner of een gezinslid toevoegen.** Ga naar Gezin → "Iemand uitnodigen" en geef de
  link door (eenmalig, 7 dagen geldig). Koppel de nieuwe gebruiker daarna aan een gezinslid.
  Wie een eigen rekening privé zet (Rekeningen → "Privé maken"), toont de andere gebruikers
  enkel nog totalen.
- **Een ander gezin op dezelfde server.** Dit gezin ziet niets van het jouwe:
  ```bash
  docker compose exec -it backend python -m app.cli create-household "Gezin Peeters" an
  ```
  Dat gezin importeert via de webinterface. De importmap op de server blijft van gezin 1.
- **Claude voor een andere gebruiker.** Een token ziet wat die gebruiker ziet:
  ```bash
  docker compose exec backend python -m app.cli --household 2 create-token claude-an --user an
  ```

Publieke registratie, betalingen en 2FA volgen pas in Sprint 12. Houd de server dus voorlopig
enkel bereikbaar via LAN of Tailscale.

## Controlelijst

- [ ] Geen port forwarding op de router; enkel LAN + Tailscale.
- [ ] `FINANCEOS_ENV=production`, `FINANCEOS_COOKIE_SECURE=true` in `.env` (rechten 600).
- [ ] Poorten 3000/3001 enkel bereikbaar vanaf NPM (Proxmox-firewall of variant B).
- [ ] Test in een aparte kloon (`~/financeos-test`) met enkel demogegevens en de gele banner.
- [ ] NPM: geldig certificaat, Force SSL, HSTS, Access List.
- [ ] Back-ups op de NAS; hersteltest groen op **Systeem**.
- [ ] `FINANCEOS_SECRET_KEY` en `FINANCEOS_BACKUP_PASSPHRASE` in je wachtwoordbeheerder.
- [ ] Claude: `./scripts/mcp-setup.sh --remote …` geeft "OK".
