# homeBudget – FinanceOS

Lokaal persoonlijk financieel platform voor KBC België-privérekeningen. Het importeert
transacties uit KBC CSV-exports, categoriseert ze, beheert budgetten en spaardoelen en laat
Claude via een **read-only** MCP-server vragen beantwoorden over de gecontroleerde cijfers.

> Status: **versie 1.7** – Sprint 12 (optioneel een publieke dienst: registratie met
> e-mailverificatie, tweestapsverificatie, abonnementen via Mollie, toegang via Cloudflare
> Tunnel; standaard uit, zie [docs/DEPLOY.md](docs/DEPLOY.md) deel 13). Versie 1.6 – Sprint 11
> (meerdere gezinnen op één installatie, gescheiden met PostgreSQL Row Level Security;
> gebruikers met rollen, uitnodigingen en privé-rekeningen). Versie 1.5 – Sprint 10
> (productie- en testomgeving op Proxmox, demodata, `scripts/update.sh`). Versie 1.4 – Sprint 9 (thuisserver): FinanceOS op een Proxmox-VM achter Nginx
> Proxy Manager, enkel thuis of via Tailscale, met Claude via HTTPS
> ([docs/DEPLOY.md](docs/DEPLOY.md)); bovenop versie 1.3 – Sprint 8 (gegevensbeheer en gezinsanalyse) afgerond: imports
> ongedaan maken, rekeningen verwijderen, alles wissen en exporteren, plus een gezinsoverzicht
> per persoon met verdeling van de gezamenlijke kosten; bovenop Sprint 7 (verwacht saldo voor de
> komende 30/60/90 dagen met waarschuwingen), Sprint 6 (besparingskansen,
> rekeningbeheer en filteren per rekening) en versie 1.0: automatisering en back-ups (Sprint 5), Claude MCP (Sprint 4), de
> webinterface (Sprint 3), de rekenmotor (Sprint 2) en de KBC-import (Sprint 1).

## Principes

- Uitsluitend lezen: geen betalingen of bankwijzigingen.
- Geen KBC-inloggegevens, geen browserautomatisatie.
- Database en rekenlogica zijn de bron van waarheid; Claude interpreteert.
- Bedragen als exacte decimalen.

## Stack

Next.js + TypeScript · Python + FastAPI · PostgreSQL · SQLAlchemy + Alembic ·
TypeScript MCP-server · Docker Compose · Pytest + Vitest

## Documentatie

- [Handleiding voor gebruikers](docs/HANDLEIDING_GEBRUIKER.md)
- [Technische handleiding voor de beheerder](docs/HANDLEIDING_BEHEERDER.md)
- [Ontwerpdocument (PDF)](docs/design/KBC_FinanceOS_Technische_Architectuur_en_Ontwikkelplan.pdf)
- [Architectuur](docs/ARCHITECTURE.md)
- [Database](docs/DATABASE.md)
- [Security](docs/SECURITY.md)
- [API & MCP-tools](docs/API.md)
- [Back-up en herstel](docs/BACKUP.md)
- [Installeren op een thuisserver (Proxmox, Nginx Proxy Manager, Tailscale)](docs/DEPLOY.md)
- [Roadmap: meerdere gezinnen en abonnement](docs/ROADMAP.md)
- [Security review](docs/SECURITY_REVIEW.md)
- [Richtlijnen voor Claude Code](CLAUDE.md)

## Starten (macOS Apple Silicon)

Vereisten: Docker Desktop. Voor lokaal ontwikkelen buiten Docker ook
[uv](https://docs.astral.sh/uv/) (Python 3.13) en Node.js 22.

```bash
./scripts/setup.sh          # maakt/vult .env aan met sterke secrets en start de stack
docker compose ps           # alle services "healthy"
```

`setup.sh` is veilig om opnieuw te draaien: het vult enkel ontbrekende waarden aan (zo krijgt
een bestaande installatie `FINANCEOS_BACKUP_PASSPHRASE`) en bouwt/start de containers.
**Bewaar `FINANCEOS_SECRET_KEY` en `FINANCEOS_BACKUP_PASSPHRASE` uit `.env` in je
wachtwoordbeheerder.** Manueel kan ook: `cp .env.example .env`, waarden invullen,
`docker compose up -d --build`.

| Service | URL |
|---|---|
| Dashboard | http://127.0.0.1:3000 |
| API | http://127.0.0.1:8000 (OpenAPI: `/docs`) |
| Health | http://127.0.0.1:8000/health/ready |
| PostgreSQL | 127.0.0.1:5432 |

Migraties draaien automatisch bij het starten van de backend.

**Eerste keer aanmelden:** open http://127.0.0.1:3000 en maak een lokaal FinanceOS-account aan
(gebruikersnaam + wachtwoord van minstens 12 tekens; dit is niet je KBC-login). Wachtwoord
vergeten of een gebruiker aanmaken vanaf de terminal:

```bash
docker compose exec backend python -m app.cli set-password <gebruikersnaam>
```

## KBC-verrichtingen importeren

1. Exporteer je verrichtingen in KBC Touch als CSV.
2. Plaats het bestand in `data/imports/`: binnen enkele minuten wordt het automatisch
   ingelezen (melding in **Meldingen**). Of kies het op http://127.0.0.1:3000/import, of
   `docker compose exec backend python -m app.cli import /data/imports/<bestand>.csv`.

Een bestand dat een of meer ongeldige rijen bevat, wordt volledig geweigerd (niets opgeslagen) met
een foutmelding per rij. Overlappende exports opnieuw importeren is veilig: dubbele verrichtingen
worden overgeslagen. Saldi zijn de laatst geïmporteerde, geen live KBC-saldi.

Na elke import worden verrichtingen automatisch gecategoriseerd en terugkerende betalingen
herkend. Opnieuw berekenen (bv. na een upgrade) gebeurt ook bij het starten van de backend, of manueel:
`docker compose exec backend python -m app.cli process`

## Automatisering, meldingen en back-ups

De backend werkt op de achtergrond (zolang Docker draait; gemiste taken worden ingehaald):

- **Importdetectie**: nieuwe CSV's in `data/imports/` worden ingelezen (elk bestand één keer).
- **Meldingen** (zijbalk, met badge): budget bijna op of overschreden, prijswijziging van een
  abonnement, lang geen import, mislukte import/back-up, back-ups niet ingesteld.
- **Rapporten**: het maandrapport van vorige maand wordt bewaard zodra die maand volledig
  geïmporteerd is; elke maand ook manueel te maken en als Markdown te downloaden.
- **Back-ups**: dagelijks versleuteld in `data/backups/`, 14 bewaard, wekelijks automatisch
  teruggezet in een testdatabase. Status en knoppen op de pagina **Systeem**.
  Herstellen en verhuizen naar een nieuwe Mac: [docs/BACKUP.md](docs/BACKUP.md).

## Besparen en meerdere rekeningen

- **Rekeningen** (pagina Rekeningen): geef elke rekening een naam en soort (zicht, spaar,
  gezamenlijk, andere). Een verborgen rekening telt niet mee in overzichten, budgetten,
  besparingen en wat Claude ziet; de verrichtingen blijven bij Transacties.
- **Rekeningkeuze** op Overzicht, Budgetten en Besparen: alle rekeningen, een soort of één
  rekening.
- **Besparen**: dubbele of overlappende abonnementen, prijsstijgingen, categorieën boven je
  eigen gemiddelde en bankkosten, telkens met bedrag per maand/jaar, zekerheid en de cijfers
  erachter. Kansen kan je verbergen; nieuwe kansen vanaf € 50 per jaar geven een melding.
  Claude: "Waar kan ik besparen?" (tool `get_savings_opportunities`).

## Cashflowvoorspelling

- **Cashflow** (pagina Cashflow): verwacht saldo voor de komende 30, 60 of 90 dagen, per
  rekening of samen. Vertrekpunt is het laatst geïmporteerde saldo; daarbij komen je
  terugkerende inkomsten en uitgaven (loon, huur, abonnementen) en het gemiddelde van je
  variabele uitgaven van de voorbije 90 dagen. Je ziet het laagste punt, de opbouw en elk
  verwacht vast bedrag.
- **Waarschuwing** wanneer een rekening onder haar drempel dreigt te zakken (standaard € 0,
  instelbaar bij Rekeningen), ook als melding.
- Claude: "Hoe staat mijn rekening eind volgende maand?" (tool `get_cashflow_forecast`).
- Het is een prognose, geen zekerheid: klopt een terugkerend bedrag niet, pas het aan of
  negeer het bij Abonnementen.

## Gegevensbeheer en gezin

- **Import ongedaan maken** (pagina Import): verwijdert de verrichtingen van die import; je kan
  het bestand daarna opnieuw importeren.
- **Rekening verwijderen** (pagina Rekeningen) en **alles wissen** (pagina Gegevens), telkens
  met je wachtwoord. Login, categorieën, regels, budgetten, spaardoelen en gezinsleden blijven;
  back-ups in `data/backups` en CSV's in `data/imports` verwijder je zelf.
- **Exporteren** (pagina Gegevens): CSV voor Excel/Numbers, per rekening en periode.
- **Gezin** (pagina Gezin): voeg gezinsleden toe, kies bij Rekeningen bij wie elke rekening
  hoort en duid de gezamenlijke rekening aan. Je ziet inkomsten en uitgaven per persoon, de
  gezinskosten per categorie en hoe de gezamenlijke kosten verdeeld zijn (gelijk, volgens
  afgesproken percentages of naar inkomen). Heeft je partner een rekening bij een andere bank,
  geef dan dat rekeningnummer op zodat stortingen herkend worden.
- Claude: "Wie droeg dit jaar het meest bij aan de gezamenlijke rekening?" (tool
  `get_household_summary`).

## Claude koppelen (MCP)

Vereist Node.js 22 op de Mac en een draaiende stack (`docker compose up -d`).

```bash
./scripts/mcp-setup.sh      # bouwt apps/mcp-server, maakt API-token 'claude' → ~/.financeos/mcp-token
claude                      # in deze map: keur de server 'financeos' uit .mcp.json goed
```

Vraag daarna bv. "Maak het maandrapport van vorige maand" of "Waar ging mijn geld naartoe dit
kwartaal?". Claude kan enkel lezen, ziet geen volledige rekeningnummers of mededelingen, en de
cijfers komen altijd uit FinanceOS. Claude Desktop en tokenbeheer: zie [docs/API.md](docs/API.md).

Draait FinanceOS op een thuisserver, dan koppel je Claude op de Mac via HTTPS:
`./scripts/mcp-setup.sh --remote https://financeos.<jouwdomein> <gebruiker>@<server>`
(zie [docs/DEPLOY.md](docs/DEPLOY.md)).

## Thuisserver

FinanceOS kan ook op een Linux-VM (bv. Proxmox) draaien achter een HTTPS-reverse proxy, enkel
bereikbaar op het thuisnetwerk of via Tailscale: `./scripts/setup.sh --server <LAN-IP>`.
Stap voor stap, inclusief firewall, back-ups naar een NAS en verhuizen van de Mac:
[docs/DEPLOY.md](docs/DEPLOY.md). Een testomgeving met fictieve demogegevens draait op
dezelfde VM (`--test`, aparte kloon). Bijwerken overal met `./scripts/update.sh`.

## Tests

```bash
cd apps/backend && uv sync && cd ../frontend && npm ci && cd ../mcp-server && npm ci && cd ../..
./scripts/test.sh                 # ruff + pytest + tsc + vitest + MCP (vereist draaiende db)
./scripts/integration-test.sh     # volledige stack in een aparte, tijdelijke omgeving (~2 min)
cd apps/mcp-server && npm run smoke   # alle MCP-tools tegen je eigen draaiende stack
```

Stoppen: `docker compose down` (data blijft bewaard in het volume `db-data`;
`docker compose down -v` wist ook de database).

Screenshots met **fictieve** testdata:

![Overzicht](docs/screenshots/sprint3-overzicht.png)
![Transacties](docs/screenshots/sprint3-transacties.png)
![Budgetten](docs/screenshots/sprint3-budgetten.png)
![Import](docs/screenshots/sprint1-import.png)
