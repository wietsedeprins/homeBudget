#!/usr/bin/env bash
# Eerste installatie of upgrade van FinanceOS op macOS (Apple Silicon) – idempotent.
#  - controleert Docker, Node.js 22 en uv;
#  - maakt .env aan met willekeurige secrets (bestaat .env al: enkel ontbrekende
#    instellingen toevoegen, nooit bestaande waarden wijzigen);
#  - maakt data/imports en data/backups aan;
#  - bouwt en start de stack en wacht tot alles gezond is.
# Secrets worden nooit getoond; ze staan enkel in .env (rechten 600).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

need() { command -v "$1" >/dev/null 2>&1 || { echo "Ontbreekt: $1 – $2" >&2; exit 1; }; }
need docker "installeer Docker Desktop (https://www.docker.com/products/docker-desktop/)"
need openssl "standaard aanwezig op macOS"
docker info >/dev/null 2>&1 || { echo "Docker draait niet: start Docker Desktop." >&2; exit 1; }
command -v node >/dev/null 2>&1 || echo "Let op: Node.js 22 ontbreekt (nodig voor de MCP-server)."
command -v uv >/dev/null 2>&1 || echo "Let op: uv ontbreekt (enkel nodig voor tests buiten Docker)."

# Waarde van een sleutel in .env (leeg als hij ontbreekt).
get() { grep -E "^$1=" .env | tail -n1 | cut -d= -f2- || true; }
# Sleutel zetten als hij ontbreekt of leeg/standaard is; bestaande echte waarden blijven.
ensure() {
  local key="$1" value="$2" current
  current="$(get "$key")"
  if [[ -z "$current" || "$current" == "change-me" ]]; then
    if grep -qE "^$key=" .env; then
      local tmp; tmp="$(mktemp)"
      awk -v k="$key" -v v="$value" -F= '$1==k {print k"="v; next} {print}' .env > "$tmp"
      cat "$tmp" > .env && rm -f "$tmp"
    else
      printf '%s=%s\n' "$key" "$value" >> .env
    fi
    echo "  $key ingesteld"
  fi
}

echo "==> Configuratie (.env)"
if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "  .env aangemaakt uit .env.example"
fi
chmod 600 .env
DB_VOLUME_EXISTS=false
docker volume inspect financeos_db-data >/dev/null 2>&1 && DB_VOLUME_EXISTS=true
OLD_DB_PASSWORD="$(get POSTGRES_PASSWORD)"
ensure POSTGRES_PASSWORD "$(openssl rand -hex 24)"
# PostgreSQL neemt POSTGRES_PASSWORD enkel over bij de allereerste start. Werd het
# standaardwachtwoord vervangen terwijl de database al bestaat, dan ook in de database wijzigen.
SYNC_DB_PASSWORD=false
if [[ "$DB_VOLUME_EXISTS" == true && "$(get POSTGRES_PASSWORD)" != "$OLD_DB_PASSWORD" ]]; then
  SYNC_DB_PASSWORD=true
fi
if [[ -z "$(get FINANCEOS_SECRET_KEY)" || "$(get FINANCEOS_SECRET_KEY)" == "change-me" ]]; then
  if [[ "$DB_VOLUME_EXISTS" == true ]]; then
    echo "  Let op: FINANCEOS_SECRET_KEY is niet ingesteld maar er bestaat al een database." >&2
    echo "  Zet de oorspronkelijke sleutel in .env; een nieuwe sleutel maakt rekeningen onherkenbaar." >&2
    exit 1
  fi
  ensure FINANCEOS_SECRET_KEY "$(openssl rand -hex 32)"
fi
if [[ -z "$(get FINANCEOS_BACKUP_PASSPHRASE)" ]]; then
  ensure FINANCEOS_BACKUP_PASSPHRASE "$(openssl rand -base64 33 | tr -d '/+=\n' | cut -c1-40)"
  echo "  Bewaar FINANCEOS_BACKUP_PASSPHRASE (en FINANCEOS_SECRET_KEY) uit .env ook in je"
  echo "  wachtwoordbeheerder: zonder kan niemand de back-ups openen of herstellen."
fi

echo "==> Mappen"
mkdir -p data/imports data/backups

if [[ "$SYNC_DB_PASSWORD" == true ]]; then
  echo "==> Nieuw databasewachtwoord instellen in de bestaande database"
  docker compose up -d --wait db
  # Via de lokale socket in de container (geen oud wachtwoord nodig); de nieuwe waarde komt
  # uit de omgeving van de container, niet uit de shellgeschiedenis van de Mac.
  docker compose exec -T db sh -c \
    'echo "ALTER USER \"$POSTGRES_USER\" PASSWORD :'"'"'pw'"'"';" | psql -q -v ON_ERROR_STOP=1 -v pw="$POSTGRES_PASSWORD" -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
fi

echo "==> Stack bouwen en starten (eerste keer enkele minuten)"
docker compose up -d --build --wait
docker compose ps

cat <<'MSG'

FinanceOS draait:
  Dashboard  http://127.0.0.1:3000   (maak bij de eerste keer een lokaal account aan)
  API        http://127.0.0.1:8000/docs

Volgende stappen:
  - Zet KBC-exports (CSV) in data/imports: ze worden automatisch ingelezen.
  - Claude koppelen: ./scripts/mcp-setup.sh
  - Back-ups staan in data/backups (versleuteld); kopieer ze ook naar een externe schijf.
MSG
