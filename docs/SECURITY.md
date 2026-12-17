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
