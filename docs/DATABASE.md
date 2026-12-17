# Database

PostgreSQL, beheerd via SQLAlchemy-modellen (`apps/backend/app/models/`) en Alembic-migraties
(`apps/backend/alembic/versions/`).

## Migraties

| Revisie | Inhoud |
|---|---|
| 0001 | Baseline (leeg) |
| 0002 | `bank_connections`, `accounts`, `imports`, `transactions`, `audit_logs` |

## Tabellen (geïmplementeerd)

### bank_connections
Gegevensbron per provider (`kbc_csv`, later PSD2). `provider` is uniek.

### accounts
| Kolom | Toelichting |
|---|---|
| `iban_hmac` | HMAC-SHA256 van het IBAN met `FINANCEOS_SECRET_KEY` (uniek). Volledig IBAN wordt nooit opgeslagen. |
| `iban_masked` | `BE** **** **** 7034` voor weergave |
| `name` | Rubrieknaam uit KBC (bv. "Zichtrekening"); de naam van de rekeninghouder wordt niet bewaard |
| `currency` | ISO-code |

### imports
Elke importpoging, ook mislukte: `filename`, `file_sha256`, `status` (`completed`/`failed`),
`period_start`/`period_end`, `rows_total`/`rows_imported`/`rows_duplicate`/`rows_error`,
`errors` en `warnings` (JSONB, max. 100, zonder bedragen of rekeningnummers).

### transactions
`account_id`, `import_id`, `external_transaction_id`, `fingerprint`, `booking_date`, `value_date`,
`description`, `counterparty`, `counterparty_iban_hmac`, `counterparty_iban_masked`,
`structured_reference`, `free_message`, `amount` (NUMERIC(14,2), negatief = uitgave),
`balance_after` (NUMERIC(14,2), saldo volgens de bank), `currency`, `transaction_type`
(`credit`/`debit`), `source`, `created_at`.

Niet overgenomen uit de KBC-export: afschriftnummer, BIC en adres van de tegenpartij.

### audit_logs
`action`, `entity`, `entity_id`, `details` (JSONB, enkel tellingen en status).

## Deduplicatie

- Uniek: `(account_id, fingerprint)` en, waar aanwezig, `(account_id, external_transaction_id)`.
- KBC-CSV's hebben geen transactiereferentie. De fingerprint is een SHA-256 over rekening (HMAC),
  boekdatum, valutadatum, bedrag, munt, tegenrekening (HMAC), omschrijving, gestructureerde
  mededeling en een **volgnummer** voor identieke verrichtingen binnen hetzelfde bestand (twee
  keer koffie op dezelfde dag blijven twee verrichtingen).
- Afschriftnummer en saldo zitten niet in de fingerprint: die kunnen tussen exports wijzigen.
- Inserts gebruiken `ON CONFLICT DO NOTHING`; het aantal overgeslagen rijen wordt geregistreerd.

## Gepland

`users` (authenticatie), `categories`, `categorization_rules`, `budgets`,
`recurring_transactions`, `savings_goals` (Sprint 2), `ai_insights` (Sprint 4).
Transacties krijgen dan `category_id` en `is_recurring`.

## Regels

- Geldbedragen: `NUMERIC(14,2)` / `Money`, nooit floating-point.
- Schemawijzigingen uitsluitend via Alembic.
