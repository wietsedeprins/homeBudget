# Database

PostgreSQL, beheerd via SQLAlchemy-modellen en Alembic-migraties.

## Tabellen

| Tabel | Inhoud |
|---|---|
| users | Lokale gebruiker en authenticatiegegevens |
| bank_connections | Bank/provider, verbindingsstatus, metadata |
| accounts | Rekeningen met beperkte identificatie (gemaskeerd IBAN) |
| transactions | Genormaliseerde bankverrichtingen |
| categories | Uitgaven- en inkomenscategorieën |
| categorization_rules | Herkenningsregels op omschrijving/tegenpartij |
| budgets | Budgetten per periode en categorie |
| recurring_transactions | Vaste betalingen en abonnementen |
| savings_goals | Spaardoelen en voortgang |
| imports | Importbestanden, periodes, aantallen, validatieresultaten |
| audit_logs | Toegangshandelingen en wijzigingen |
| ai_insights | Gegenereerde inzichten met bronperiode en timestamp |

## Kernvelden `transactions`

`id`, `account_id`, `external_transaction_id`, `booking_date`, `value_date`, `description`,
`counterparty`, `amount` (NUMERIC, exact), `currency`, `category_id`, `transaction_type`,
`is_recurring`, `source`, `import_id`, `fingerprint`, `created_at`

## Regels

- Geldbedragen: `NUMERIC(14,2)`, nooit floating-point.
- Uniekheid: `(account_id, external_transaction_id)` waar beschikbaar; anders `(account_id, fingerprint)`.
- Schemawijzigingen uitsluitend via Alembic.
