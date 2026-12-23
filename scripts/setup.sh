#!/usr/bin/env bash
# Eerste installatie of upgrade van FinanceOS – idempotent.
#   ./scripts/setup.sh                 Mac (Apple Silicon), alles enkel op 127.0.0.1
#   ./scripts/setup.sh --server <ip>   thuisserver (Linux-VM) achter een HTTPS-reverse proxy:
#                                      frontend luistert op <ip>:3000, Secure-cookie, productie
#   ./scripts/setup.sh --server <ip> --test
#                                      testomgeving op dezelfde VM, in een APARTE kloon:
#                                      project financeos-test, poorten 3001/8001/5433, eigen
#                                      database en secrets, fictieve demogegevens
#                                      (zie docs/DEPLOY.md)
#  - controleert Docker, Node.js 22 en uv;
#  - maakt .env aan met willekeurige secrets (bestaat .env al: enkel ontbrekende
#    instellingen toevoegen, nooit bestaande waarden wijzigen);
#  - maakt data/imports en data/backups aan;
#  - bouwt en start de stack en wacht tot alles gezond is.
# Secrets worden nooit getoond; ze staan enkel in .env (rechten 600).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

SERVER_BIND=""
TEST_ENV=false
if [[ "${1:-}" == "--server" ]]; then
  SERVER_BIND="${2:-}"
  [[ "${3:-}" == "--test" ]] && TEST_ENV=true
  if [[ ! "$SERVER_BIND" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ || "$SERVER_BIND" == "0.0.0.0" ]]; then
    echo "Geef het LAN-adres van deze server, bv. ./scripts/setup.sh --server 192.168.1.20" >&2
    echo "(niet 0.0.0.0: luister enkel op het netwerk waar de reverse proxy staat)." >&2
    exit 1
  fi
fi

need() { command -v "$1" >/dev/null 2>&1 || { echo "Ontbreekt: $1 – $2" >&2; exit 1; }; }
need docker "installeer Docker (Mac: Docker Desktop; server: Docker Engine + compose-plugin)"
need openssl "standaard aanwezig op macOS; op Debian/Ubuntu: apt install openssl"
docker info >/dev/null 2>&1 || { echo "Docker draait niet (of geen rechten: groep docker)." >&2; exit 1; }
if [[ -z "$SERVER_BIND" ]]; then
  command -v node >/dev/null 2>&1 || echo "Let op: Node.js 22 ontbreekt (nodig voor de MCP-server)."
  command -v uv >/dev/null 2>&1 || echo "Let op: uv ontbreekt (enkel nodig voor tests buiten Docker)."
fi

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

# Sleutel altijd op deze waarde zetten (voor de serverinstellingen).
setval() {
  local key="$1" value="$2"
  [[ "$(get "$key")" == "$value" ]] && return 0
  if grep -qE "^$key=" .env; then
    local tmp; tmp="$(mktemp)"
    awk -v k="$key" -v v="$value" -F= '$1==k {print k"="v; next} {print}' .env > "$tmp"
    cat "$tmp" > .env && rm -f "$tmp"
  else
    printf '%s=%s\n' "$key" "$value" >> .env
  fi
  echo "  $key=$value"
}

echo "==> Configuratie (.env)"
if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "  .env aangemaakt uit .env.example"
fi
chmod 600 .env

if [[ -n "$SERVER_BIND" ]]; then
  # Een kloon is ofwel productie ofwel test, nooit beide: zo deelt de test nooit een database.
  CURRENT_ENV="$(get FINANCEOS_ENV)"
  if [[ "$TEST_ENV" == true && "$CURRENT_ENV" == production ]]; then
    echo "Deze map is de productieomgeving. Maak voor de test een aparte kloon (docs/DEPLOY.md)." >&2
    exit 1
  fi
  if [[ "$TEST_ENV" == false && "$CURRENT_ENV" == test ]]; then
    echo "Deze map is de testomgeving; gebruik --test of een aparte kloon voor productie." >&2
    exit 1
  fi
  echo "==> Serverinstellingen"
  setval FINANCEOS_COOKIE_SECURE true
  setval FINANCEOS_FRONTEND_BIND "$SERVER_BIND"
  if [[ "$TEST_ENV" == true ]]; then
    setval COMPOSE_PROJECT_NAME financeos-test
    setval FINANCEOS_ENV test
    setval FINANCEOS_FRONTEND_PORT 3001
    setval FINANCEOS_BACKEND_PORT 8001
    setval POSTGRES_HOST_PORT 5433
  else
    setval COMPOSE_PROJECT_NAME financeos
    setval FINANCEOS_ENV production
  fi
fi
PROJECT="$(get COMPOSE_PROJECT_NAME | grep . || echo financeos)"

DB_VOLUME_EXISTS=false
docker volume inspect "${PROJECT}_db-data" >/dev/null 2>&1 && DB_VOLUME_EXISTS=true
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

# shellcheck source=check-proxy-network.sh
source "$(dirname "$0")/check-proxy-network.sh"
check_proxy_network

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

if [[ "$TEST_ENV" == true ]]; then
  echo "==> Fictieve demogegevens (enkel in een lege testdatabase)"
  docker compose exec -T backend python -m app.cli seed-demo || true
fi

if [[ -n "$SERVER_BIND" ]]; then
  PORT="$(get FINANCEOS_FRONTEND_PORT | grep . || echo 3000)"
  cat <<MSG

FinanceOS ($(get FINANCEOS_ENV)) draait op http://$SERVER_BIND:$PORT (enkel voor de reverse proxy).
Volgende stappen (docs/DEPLOY.md):
  - Proxy host in Nginx Proxy Manager met SSL; open FinanceOS enkel via https://.
  - Firewall: poort $PORT enkel vanaf het adres van Nginx Proxy Manager.
  - Back-ups naar je NAS: FINANCEOS_BACKUP_PATH in .env.
  - Claude op je Mac: ./scripts/mcp-setup.sh --remote https://<adres> <gebruiker>@<server>
MSG
  exit 0
fi

cat <<'MSG'

FinanceOS draait:
  Dashboard  http://127.0.0.1:3000   (maak bij de eerste keer een lokaal account aan)
  API        http://127.0.0.1:8000/docs

Volgende stappen:
  - Zet KBC-exports (CSV) in data/imports: ze worden automatisch ingelezen.
  - Claude koppelen: ./scripts/mcp-setup.sh
  - Back-ups staan in data/backups (versleuteld); kopieer ze ook naar een externe schijf.
MSG
