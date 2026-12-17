# homeBudget – FinanceOS

Lokaal persoonlijk financieel platform voor KBC België-privérekeningen. Het importeert
transacties uit KBC CSV-exports, categoriseert ze, beheert budgetten en spaardoelen en laat
Claude via een **read-only** MCP-server vragen beantwoorden over de gecontroleerde cijfers.

> Status: projectvoorbereiding. De applicatiecode wordt opgebouwd vanaf Sprint 0.

## Principes

- Uitsluitend lezen: geen betalingen of bankwijzigingen.
- Geen KBC-inloggegevens, geen browserautomatisatie.
- Database en rekenlogica zijn de bron van waarheid; Claude interpreteert.
- Bedragen als exacte decimalen.

## Stack

Next.js + TypeScript · Python + FastAPI · PostgreSQL · SQLAlchemy + Alembic ·
TypeScript MCP-server · Docker Compose · Pytest + Vitest

## Documentatie

- [Ontwerpdocument (PDF)](docs/design/KBC_FinanceOS_Technische_Architectuur_en_Ontwikkelplan.pdf)
- [Architectuur](docs/ARCHITECTURE.md)
- [Database](docs/DATABASE.md)
- [Security](docs/SECURITY.md)
- [API & MCP-tools](docs/API.md)
- [Richtlijnen voor Claude Code](CLAUDE.md)

## Starten

Installatie-instructies volgen na Sprint 0 (Docker Compose op macOS Apple Silicon).
