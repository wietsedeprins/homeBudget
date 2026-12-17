#!/usr/bin/env bash
# Voert alle tests uit: backend (pytest + ruff), frontend en MCP-server (Vitest + typecheck).
# Databasetests gebruiken de PostgreSQL uit docker compose (poort uit POSTGRES_HOST_PORT, standaard 5432).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

if [[ -f "$ROOT/.env" ]]; then
  set -a; source "$ROOT/.env"; set +a
fi

echo "==> Backend"
(
  cd "$ROOT/apps/backend"
  export POSTGRES_HOST=127.0.0.1 POSTGRES_PORT="${POSTGRES_HOST_PORT:-5432}"
  export FINANCEOS_REQUIRE_DB="${FINANCEOS_REQUIRE_DB:-1}"
  # Back-uptests: pg_dump/pg_restore uit de databasecontainer (versie = server).
  export FINANCEOS_PG_BIN_DIR="${FINANCEOS_PG_BIN_DIR:-$ROOT/scripts/pgtools}"
  uv run ruff check .
  uv run ruff format --check .
  uv run pytest
)

echo "==> Frontend"
(
  cd "$ROOT/apps/frontend"
  npm run typecheck
  npm test
)

echo "==> MCP-server"
(
  cd "$ROOT/apps/mcp-server"
  npm run typecheck
  npm test
  npm run build
)

echo "Alle tests geslaagd."
