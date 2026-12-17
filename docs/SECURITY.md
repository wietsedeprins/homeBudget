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

Nog te doen: authenticatie van de webinterface (vóór gebruik met echte data, uiterlijk Sprint 3),
versleutelde back-ups (Sprint 5).
