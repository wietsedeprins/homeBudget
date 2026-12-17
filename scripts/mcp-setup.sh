#!/usr/bin/env bash
# Zet de FinanceOS MCP-server op voor Claude (Code/Desktop):
#  1. bouwt apps/mcp-server (npm ci + build);
#  2. maakt een read-only API-token aan in de draaiende backend (docker compose);
#  3. bewaart het token in ~/.financeos/mcp-token (rechten 600), nooit in de repository.
# Gebruik: ./scripts/mcp-setup.sh [tokennaam]   (standaard: claude)
# Een bestaand token met dezelfde naam eerst intrekken:
#   docker compose exec backend python -m app.cli revoke-token <naam>
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
NAME="${1:-claude}"
TOKEN_FILE="${FINANCEOS_API_TOKEN_FILE:-$HOME/.financeos/mcp-token}"

echo "==> MCP-server bouwen"
(cd "$ROOT/apps/mcp-server" && npm ci --no-audit --no-fund && npm run build)

echo "==> API-token '$NAME' aanmaken"
OUTPUT="$(cd "$ROOT" && docker compose exec -T backend python -m app.cli create-token "$NAME")"
TOKEN="$(printf '%s\n' "$OUTPUT" | grep -E '^fos_' | head -n1 || true)"
if [[ -z "$TOKEN" ]]; then
  echo "Kon geen token aanmaken (draait de backend? bestaat '$NAME' al?)." >&2
  exit 1
fi

umask 077
mkdir -p "$(dirname "$TOKEN_FILE")"
chmod 700 "$(dirname "$TOKEN_FILE")"
printf '%s\n' "$TOKEN" > "$TOKEN_FILE"
chmod 600 "$TOKEN_FILE"
unset TOKEN OUTPUT

echo "Token opgeslagen in $TOKEN_FILE (rechten 600)."
echo "Claude Code: start 'claude' in $ROOT en keur de server 'financeos' uit .mcp.json goed."
echo "Claude Desktop: zie docs/API.md (sectie MCP-server)."
