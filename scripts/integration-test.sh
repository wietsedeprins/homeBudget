#!/usr/bin/env bash
# Integratietests in een aparte, tijdelijke Compose-stack (project financeos-it).
# Je eigen stack, database, imports en back-ups worden niet aangeraakt.
# Extra compose-bestanden (bv. voor een bedrijfsproxy) via FOS_IT_EXTRA_COMPOSE="-f x.yml".
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PROJECT=financeos-it
WORK="$(mktemp -d "${TMPDIR:-/tmp}/financeos-it.XXXXXX")"
mkdir -p "$WORK/imports" "$WORK/backups"
chmod 777 "$WORK/backups"   # schrijfbaar voor de backendgebruiker (uid 10001) op Linux
: > "$WORK/empty.env"

export POSTGRES_PASSWORD="$(openssl rand -hex 16)"
export FINANCEOS_SECRET_KEY="$(openssl rand -hex 32)"
export FINANCEOS_BACKUP_PASSPHRASE="$(openssl rand -hex 24)"
export POSTGRES_HOST_PORT=15432 FINANCEOS_BACKEND_PORT=18000 FINANCEOS_FRONTEND_PORT=13000
export FINANCEOS_IMPORT_PATH="$WORK/imports" FINANCEOS_BACKUP_PATH="$WORK/backups"

COMPOSE="docker compose -p $PROJECT --env-file $WORK/empty.env -f $ROOT/docker-compose.yml ${FOS_IT_EXTRA_COMPOSE:-}"
cleanup() {
  $COMPOSE down -v --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$WORK"
}
trap cleanup EXIT

echo "==> MCP-server bouwen"
(cd "$ROOT/apps/mcp-server" && npm ci --no-audit --no-fund >/dev/null && npm run build >/dev/null)

echo "==> Teststack starten ($PROJECT)"
$COMPOSE up -d --build --wait

echo "==> Integratietests"
cd "$ROOT/apps/backend"
FOS_IT_BACKEND=http://127.0.0.1:18000 FOS_IT_FRONTEND=http://127.0.0.1:13000 \
FOS_IT_IMPORTS="$WORK/imports" FOS_IT_BACKUPS="$WORK/backups" FOS_IT_COMPOSE="$COMPOSE" \
  uv run pytest "$ROOT/tests/integration" -v -p no:cacheprovider
echo "Integratietests geslaagd."
