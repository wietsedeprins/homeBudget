# Back-up en herstel

## Wat wordt bewaard

Een back-up is één bestand `financeos-<datum>.fosbak` in `data/backups` met de volledige
database (verrichtingen, rekeningen, categorieën, regels, budgetten, spaardoelen, rapporten,
gebruikers, tokens). Formaat:

```
"FOSBAK1\n" | zout (16 B) | nonce (12 B) | AES-256-GCM( manifest + pg_dump custom format )
sleutel = scrypt(FINANCEOS_BACKUP_PASSPHRASE, zout, n=2^15, r=8, p=1)
```

Het manifest bevat aanmaakdatum, schemaversie, aantal rijen per tabel en een vingerafdruk
(geen waarde) van `FINANCEOS_SECRET_KEY`. Zonder wachtwoordzin is het bestand onleesbaar; een
gewijzigd of beschadigd bestand wordt geweigerd.

## Instellen

`./scripts/setup.sh` zet een willekeurige `FINANCEOS_BACKUP_PASSPHRASE` in `.env` als die nog
ontbreekt. **Bewaar die wachtwoordzin én `FINANCEOS_SECRET_KEY` in je wachtwoordbeheerder**:
zonder de wachtwoordzin is een back-up onbruikbaar, zonder de sleutel worden rekeningen bij
latere imports niet herkend.

| Variabele | Standaard | |
|---|---|---|
| `FINANCEOS_BACKUP_PASSPHRASE` | leeg (geen back-ups) | min. 16 tekens |
| `FINANCEOS_BACKUP_INTERVAL_HOURS` | 24 | |
| `FINANCEOS_BACKUP_KEEP` | 14 | oudere bestanden worden verwijderd |
| `FINANCEOS_RESTORE_TEST_DAYS` | 7 | |
| `FINANCEOS_BACKUP_PATH` | `./data/backups` | map op de Mac (bv. een externe schijf) |

Kopieer `data/backups` regelmatig naar een andere schijf of cloudopslag; de bestanden zijn al
versleuteld.

## Automatisch testen

De backend zet de laatste back-up wekelijks terug in een tijdelijke database
(`<db>_restoretest`), vergelijkt schemaversie en rijen per tabel met het manifest en
verwijdert de tijdelijke database. Resultaat: pagina **Systeem** en bij een fout een melding.
Manueel: knop "Hersteltest nu" of `docker compose exec backend python -m app.cli restore-test`.

## Herstellen

```bash
docker compose exec backend python -m app.cli restore /data/backups/<bestand>.fosbak
docker compose restart backend
```

1. Het bestand wordt ontsleuteld en in een nieuwe database `<db>_herstel_nieuw` teruggezet en
   gecontroleerd (zoals de hersteltest).
2. Na bevestiging (typ `HERSTEL`) worden verbindingen met de huidige database verbroken, die
   wordt hernoemd naar `<db>_voor_herstel` en de herstelde database neemt haar plaats in.
3. Herstart de backend. Een oudere `<db>_voor_herstel` van een vorig herstel wordt daarbij
   overschreven. Verwijder `<db>_voor_herstel` pas als alles klopt:
   `docker compose exec db dropdb -U financeos financeos_voor_herstel`.

Werd de back-up gemaakt met een andere `FINANCEOS_SECRET_KEY`, dan stopt het herstel (zet de
oude sleutel terug in `.env`); `--ignore-key-mismatch` gaat toch door.

## Nieuwe Mac

```bash
git clone … homeBudget && cd homeBudget
# .env: zet FINANCEOS_SECRET_KEY en FINANCEOS_BACKUP_PASSPHRASE uit je wachtwoordbeheerder
./scripts/setup.sh                 # vult de rest aan en start de stack
cp /pad/naar/<bestand>.fosbak data/backups/
docker compose exec backend python -m app.cli restore /data/backups/<bestand>.fosbak --yes
docker compose restart backend
```
