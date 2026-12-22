# Database

PostgreSQL, beheerd via SQLAlchemy-modellen (`apps/backend/app/models/`) en Alembic-migraties
(`apps/backend/alembic/versions/`).

## Migraties

| Revisie | Inhoud |
|---|---|
| 0001 | Baseline (leeg) |
| 0002 | `bank_connections`, `accounts`, `imports`, `transactions`, `audit_logs` |
| 0003 | Finance Engine: categorieën, regels, terugkerende betalingen, budgetten, spaardoelen |
| 0004 | `users`, `user_sessions` (webinterface) |
| 0005 | `api_tokens` (MCP-toegang) |
| 0006 | `notifications`, `reports`, `job_runs` (automatisering) |
| 0007 | `accounts.kind`, `accounts.is_hidden`, `insight_dismissals` (rekeningbeheer, besparingen) |
| 0008 | `accounts.low_balance_threshold` (cashflowvoorspelling) |
| 0009 | `household_members`, `household_member_ibans`, `household_settings`, `accounts.owner_member_id` (gezin) |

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
Sinds Sprint 2 ook: `category_id`, `category_source` (`rule`/`manual`/`internal`/NULL),
`rule_id`, `is_recurring`, `recurring_id`.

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

## Finance Engine (Sprint 2, migratie 0003)

### categories
`name` (uniek), `kind` (`income`/`expense`/`transfer`), `color`, `is_system`. De migratie zaait
21 systeemcategorieën (o.a. Boodschappen, Wonen, Abonnementen, Interne overschrijving,
Sparen & beleggen). Systeemcategorieën kunnen hernoemd maar niet verwijderd worden.
Categorieën van soort `transfer` tellen niet mee als inkomsten of uitgaven.

### categorization_rules
`category_id`, `field` (`description`/`counterparty`/`counterparty_iban`/`free_message`),
`match_type` (`contains`/`equals`/`starts_with`/`word`), `pattern`, `label`, `amount_sign`
(`any`/`credit`/`debit`), `priority`, `is_active`, `is_system`. Voor `counterparty_iban` is
`pattern` de HMAC en `label` het gemaskeerde nummer. De migratie zaait 66 systeemregels
(priority 10) voor bekende Belgische winkels, nutsbedrijven, telecom, abonnementen en loon.

### recurring_transactions
Gedetecteerde reeksen per rekening: `merchant_key` (uniek per rekening), `name`, `category_id`,
`frequency` (`weekly`/`monthly`/`quarterly`/`yearly`), `average_amount`, `last_amount`,
`previous_amount`, `occurrences`, `first_date`, `last_date`, `next_expected_date`,
`status` (`detected`/`confirmed`/`ignored`).

### budgets
`category_id` (enkel uitgavencategorieën), `amount` > 0, `currency`, `start_month`, `end_month`;
uniek per (categorie, startmaand). Voor een maand geldt het jongste budget dat die maand dekt.

### savings_goals
`name`, `target_amount` > 0, `currency`, `target_date`, optioneel `account_id` (voortgang =
laatst bekend saldo van die rekening) of `manual_amount`.

## Webinterface (Sprint 3, migratie 0004)

### users
`username` (uniek), `password_hash` (scrypt, nooit het wachtwoord), `created_at`, `last_login_at`.

### user_sessions
`user_id` (CASCADE), `token_hash` (SHA-256 van het sessietoken, uniek), `created_at`,
`expires_at`. Verlopen sessies worden opgeruimd bij een nieuwe aanmelding.

## Claude MCP (Sprint 4, migratie 0005)

### api_tokens
`name` (uniek), `token_hash` (SHA-256 van het token, uniek; nooit het token zelf), `prefix`
(eerste tekens, ter herkenning in `list-tokens` en logs), `created_at`, `last_used_at`,
`revoked_at`. Een ingetrokken token met dezelfde naam wordt vervangen bij `create-token`.

Inzichten (`ai_insights` uit het ontwerp) worden niet opgeslagen maar bij elke oproep uit de
actuele cijfers berekend (`app/analytics/insights.py`), zodat ze nooit verouderd zijn.

## Automatisering (Sprint 5, migratie 0006)

### notifications
Meldingen in de webinterface: `kind`, `severity` (`info`/`warning`/`error`), `title`, `body`,
`link` (pagina in de frontend), `dedup_key` (uniek; dezelfde melding verschijnt maar één keer),
`created_at`, `read_at`. Bevat nooit rekeningnummers of individuele verrichtingen. Gelezen
meldingen ouder dan 180 dagen worden opgeruimd.

### reports
Bewaarde maandrapporten: `kind` (`monthly`), `period_start`/`period_end` (uniek per soort en
periode), `title`, `content` (JSONB, dezelfde inhoud als de MCP-tool `generate_monthly_report`),
`created_at`. Opnieuw genereren vervangt het rapport.

### job_runs
Logboek van geplande taken: `job` (`import_scan`, `daily_checks`, `monthly_report`, `backup`,
`restore_test`), `status` (`running`/`ok`/`failed`), `message` (zonder gegevens),
`started_at`, `finished_at`. Importscans worden na 2 dagen opgeruimd, de rest na 180 dagen.

Back-upbestanden staan niet in de database maar in `data/backups` (zie `SECURITY.md`).

## Rekeningen en besparingen (Sprint 6, migratie 0007)

### accounts (nieuwe kolommen)
`kind` (`checking`, `savings`, `joint`, `other`; standaard `checking`) groepeert rekeningen
voor filters. `is_hidden` (standaard `false`): de rekening telt niet mee in overzichten,
budgetten, inzichten, besparingen, maandrapporten en de MCP-tools; verrichtingen blijven bewaard
en zichtbaar bij Transacties, en overschrijvingen ernaartoe blijven "intern".

### insight_dismissals
Door de gebruiker verborgen besparingskansen: `key` (uniek), `dismissed_at`. De kansen zelf
worden niet opgeslagen maar telkens live berekend.

## Cashflowvoorspelling (Sprint 7, migratie 0008)

### accounts (nieuwe kolom)
`low_balance_threshold` (`NUMERIC(14,2)`, optioneel, mag negatief): de cashflowvoorspelling
waarschuwt wanneer het verwachte saldo daaronder zakt; leeg = € 0. De voorspelling zelf wordt
niet opgeslagen maar telkens live berekend.

## Gegevensbeheer en gezin (Sprint 8, migratie 0009)

### household_members
`name` (uniek, max. 60), `split_percent` (`NUMERIC(14,2)`, optioneel, 0–100): afgesproken
aandeel in de gezamenlijke kosten bij de verdeling "afgesproken percentages".

### household_member_ibans
Rekeningnummers van een gezinslid bij een andere bank (om stortingen op de gezamenlijke
rekening te herkennen): `member_id` (cascade), `iban_hmac` (uniek), `iban_masked`. Nooit het
volledige nummer.

### household_settings
Eén rij (`id = 1`): `split_mode` = `equal` | `fixed` | `income`.

### accounts (nieuwe kolom)
`owner_member_id` → `household_members` (`SET NULL` bij verwijderen).

Gegevensbeheer (import ongedaan maken, rekening verwijderen, alles wissen) gebruikt de
bestaande tabellen; er wordt niets "zacht" verwijderd. Wat gewist is, kan enkel terug via
een nieuwe import of een back-up.

## Meerdere gezinnen (Sprint 11, migratie 0010)

### households
`id`, `name`, `created_at`. De migratie maakt gezin 1 "Mijn gezin" aan; alle bestaande
gegevens gaan daarheen.

### household_id op alle gegevens
`bank_connections`, `accounts`, `imports`, `transactions`, `categories`,
`categorization_rules`, `recurring_transactions`, `budgets`, `savings_goals`, `notifications`,
`reports`, `job_runs`, `insight_dismissals`, `household_members`, `household_member_ibans`,
`household_settings` en `audit_logs` krijgen `household_id` (FK `households`, `ON DELETE
CASCADE`, NOT NULL behalve bij `audit_logs`).
- De standaardwaarde is `app_current_household()`, het gezin van de sessie
  (`app.household_id`). De code hoeft `household_id` dus nooit zelf in te vullen.
- Unieke sleutels gelden per gezin, bv. `uq_accounts_household_iban_hmac`,
  `uq_categories_household_name`, `uq_notifications_household_dedup_key` en
  `uq_reports_household_kind_period_start`. Twee gezinnen kunnen dus hetzelfde rekeningnummer
  importeren.
- `household_settings`: één rij per gezin (`uq_household_settings_household_id`).

### Row Level Security
- Rol `financeos_app` (NOLOGIN), met DML-rechten maar geen eigenaar van de tabellen. De app
  doet bij elke verbinding `SET ROLE financeos_app`.
- Op elke tabel hierboven: `ENABLE` + `FORCE ROW LEVEL SECURITY`, met de policy
  `tenant_isolation`: `household_id = app_current_household()` voor lezen en schrijven.
- Zonder gezin in de sessie ziet de app niets (fail closed).
- Migraties, back-ups en `pg_dump` werken als eigenaar (superuser) en vallen buiten RLS.
- Na een herstel zet `app/db/rls.py` de rechten opnieuw, omdat de dump `--no-privileges` is.

### users, api_tokens, invitations (zonder RLS)
- `users`: `household_id`, `role` (`admin` | `member`, check), `member_id` (uniek, FK
  `household_members`, `SET NULL`). Bestaande gebruikers worden `admin`.
- `api_tokens`: `household_id`, `user_id` (FK `users`, `CASCADE`). Claude ziet wat die gebruiker
  ziet. Bestaande tokens gaan naar de eerste gebruiker.
- `invitations`: `household_id`, `token_hash` (uniek, SHA-256), `role`, `created_by`,
  `expires_at` (7 dagen), `accepted_at`.

Deze tabellen worden gelezen vóór het gezin bekend is (aanmelden). Daarom filtert de code er
zelf op `household_id`.

### accounts.visibility
`shared` (standaard) of `private` (check `ck_accounts_visibility_valid`). Een privé-rekening is
enkel in detail zichtbaar voor de gebruiker die aan het gezinslid-eigenaar
(`owner_member_id`) gekoppeld is. Dat filter zit in SQLAlchemy (`app/db/tenant.py`).

### category_templates, rule_templates
Kopie van de standaardcategorieën en -regels van gezin 1, zonder RLS en enkel leesbaar voor de
app. Een nieuw gezin krijgt ze via `create_household()`.

## Regels

- Geldbedragen: `NUMERIC(14,2)` / `Money`, nooit floating-point.
- Schemawijzigingen uitsluitend via Alembic.

## Publieke dienst (Sprint 12, migratie 0011)

- `users`: `email` (uniek, kleine letters), `email_verified_at`, `totp_secret` (AES-GCM),
  `totp_enabled_at`, `totp_last_step`, `recovery_codes` (JSONB met SHA-256-hashes). Geen RLS.
- `auth_tokens`: eenmalige tokens per gebruiker (`purpose` = `verify_email` |
  `reset_password` | `totp_login`), `token_hash` uniek, `attempts`, `expires_at`, `used_at`.
  Geen RLS (zoals `user_sessions`).
- `plans`: `code` (PK: `trial`, `basis`, `plus`), `name`, `price_month` (NUMERIC(14,2)),
  `currency`, `max_users`, `max_accounts` (NULL = onbeperkt), `is_public`, `sort_order`.
  Startwaarden: Proef € 0 (6/onbeperkt, niet publiek), Basis € 3,00 (2/4), Plus € 6,00
  (6/onbeperkt). De app-rol kan enkel lezen; aanpassen via `psql` (docs/DEPLOY.md, 13.4).
- `subscriptions` (RLS): één per gezin; `plan_code`, `status` (`trialing` | `active` |
  `past_due` | `canceled` | `expired`), `trial_ends_at`, `current_period_end`,
  `pending_plan_code`, `mollie_customer_id` (uniek), `mollie_subscription_id`. Gezinnen zonder
  rij (CLI, gezin van de uitbater) betalen niet.
- `billing_events` (RLS): logboek van Mollie-betalingen (`provider_ref`, `kind`, `status`,
  `amount` NUMERIC(14,2), `currency`); geen betaalgegevens.
