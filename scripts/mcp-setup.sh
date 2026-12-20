#!/usr/bin/env bash
# Zet de FinanceOS MCP-server op voor Claude (Code/Desktop):
#  1. bouwt apps/mcp-server (npm ci + build);
#  2. maakt een read-only API-token aan in de draaiende backend (docker compose);
#  3. bewaart het token in ~/.financeos/mcp-token (rechten 600), nooit in de repository.
#
# Lokaal (backend op deze computer):
#   ./scripts/mcp-setup.sh [tokennaam]                         (standaard: claude)
# Thuisserver (zie docs/DEPLOY.md): het token wordt via ssh op de server aangemaakt en Claude
# praat over HTTPS met https://<adres>/api/backend (enkel de /mcp-leesroutes):
#   ./scripts/mcp-setup.sh --remote https://financeos.thuis gebruiker@server [tokennaam]
#   (map van de repository op de server: FINANCEOS_REMOTE_DIR, standaard ~/homeBudget)
# Een bestaand token met dezelfde naam eerst intrekken:
#   docker compose exec backend python -m app.cli revoke-token <naam>
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TOKEN_FILE="${FINANCEOS_API_TOKEN_FILE:-$HOME/.financeos/mcp-token}"
URL_FILE="${FINANCEOS_API_URL_FILE:-$HOME/.financeos/api-url}"

REMOTE_URL=""
SSH_TARGET=""
if [[ "${1:-}" == "--remote" ]]; then
  REMOTE_URL="${2:-}"
  SSH_TARGET="${3:-}"
  NAME="${4:-claude}"
  if [[ ! "$REMOTE_URL" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?/?$ ]]; then
    echo "Geef het HTTPS-adres van FinanceOS, bv. https://financeos.thuis (zonder pad)." >&2
    exit 1
  fi
  if [[ ! "$SSH_TARGET" =~ ^[A-Za-z0-9._@-]+$ ]]; then
    echo "Geef de ssh-bestemming van de server, bv. gebruiker@server." >&2
    exit 1
  fi
else
  NAME="${1:-claude}"
fi
if [[ ! "$NAME" =~ ^[A-Za-z0-9_-]+$ ]]; then
  echo "Tokennaam mag enkel letters, cijfers, - en _ bevatten." >&2
  exit 1
fi

echo "==> MCP-server bouwen"
(cd "$ROOT/apps/mcp-server" && npm ci --no-audit --no-fund && npm run build)

echo "==> API-token '$NAME' aanmaken"
if [[ -n "$REMOTE_URL" ]]; then
  REMOTE_DIR="${FINANCEOS_REMOTE_DIR:-homeBudget}"
  if [[ ! "$REMOTE_DIR" =~ ^[A-Za-z0-9._/~-]+$ ]]; then
    echo "FINANCEOS_REMOTE_DIR bevat ongeldige tekens." >&2
    exit 1
  fi
  # shellcheck disable=SC2029  # de waarden zijn hierboven gevalideerd
  OUTPUT="$(ssh "$SSH_TARGET" "cd $REMOTE_DIR && docker compose exec -T backend python -m app.cli create-token $NAME")"
else
  OUTPUT="$(cd "$ROOT" && docker compose exec -T backend python -m app.cli create-token "$NAME")"
fi
TOKEN="$(printf '%s\n' "$OUTPUT" | grep -E '^fos_' | head -n1 || true)"
if [[ -z "$TOKEN" ]]; then
  echo "Kon geen token aanmaken (draait de backend? bestaat '$NAME' al?)." >&2
  exit 1
fi

umask 077
mkdir -p "$(dirname "$TOKEN_FILE")" "$(dirname "$URL_FILE")"
chmod 700 "$(dirname "$TOKEN_FILE")"
printf '%s\n' "$TOKEN" > "$TOKEN_FILE"
chmod 600 "$TOKEN_FILE"
unset TOKEN OUTPUT
echo "Token opgeslagen in $TOKEN_FILE (rechten 600)."

if [[ -n "$REMOTE_URL" ]]; then
  printf '%s/api/backend\n' "${REMOTE_URL%/}" > "$URL_FILE"
  echo "Server-URL opgeslagen in $URL_FILE: $(cat "$URL_FILE")"
  echo "==> Verbinding testen"
  # Token via stdin (--config -), zodat het niet in de proceslijst verschijnt.
  if printf 'header = "Authorization: Bearer %s"\n' "$(cat "$TOKEN_FILE")" |
    curl -fsS -o /dev/null --config - "${REMOTE_URL%/}/api/backend/mcp/balances"; then
    echo "OK: de MCP-routes zijn bereikbaar via HTTPS."
  else
    echo "Let op: ${REMOTE_URL%/}/api/backend/mcp/balances niet bereikbaar (certificaat? DNS?)." >&2
    echo "Zie docs/DEPLOY.md, sectie 'Claude op je Mac'." >&2
  fi
else
  rm -f "$URL_FILE"
fi

echo "Claude Code: start 'claude' in $ROOT en keur de server 'financeos' uit .mcp.json goed."
echo "Claude Desktop: zie docs/API.md (sectie MCP-server)."
