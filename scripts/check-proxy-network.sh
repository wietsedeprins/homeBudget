# shellcheck shell=bash
# Gedeeld door setup.sh en update.sh (wordt ingelezen met "source", vanuit de projectmap).
# Bij variant B (NPM als container op dezelfde VM, docs/DEPLOY.md) moet het Docker-netwerk van
# NPM bestaan vóór Compose start; anders faalt Compose met "declared as external, but could
# not be found". Deze controle geeft dan de netwerken die er wel zijn.
check_proxy_network() {
  local compose_file network candidates
  compose_file="$(grep -E '^COMPOSE_FILE=' .env 2>/dev/null | tail -n1 | cut -d= -f2- || true)"
  compose_file="${COMPOSE_FILE:-$compose_file}"
  [[ "$compose_file" == *docker-compose.npm-network.yml* ]] || return 0
  network="$(grep -E '^FINANCEOS_PROXY_NETWORK=' .env 2>/dev/null | tail -n1 | cut -d= -f2- || true)"
  network="${FINANCEOS_PROXY_NETWORK:-${network:-npm_default}}"
  if docker network inspect "$network" >/dev/null 2>&1; then
    return 0
  fi
  echo "Het Docker-netwerk van Nginx Proxy Manager '$network' bestaat niet op deze machine." >&2
  candidates="$(docker network ls --format '{{.Name}}' | grep -viE '^(bridge|host|none)$' || true)"
  if [[ -n "$candidates" ]]; then
    echo "Beschikbare netwerken:" >&2
    echo "$candidates" | sed 's/^/  - /' >&2
  fi
  echo "Zoek het netwerk van NPM (docker inspect <npm-container> --format '{{json .NetworkSettings.Networks}}')" >&2
  echo "en zet de juiste naam in .env: FINANCEOS_PROXY_NETWORK=<naam>." >&2
  echo "Of laat variant B weg: verwijder COMPOSE_FILE uit .env en koppel NPM via het LAN-IP (variant A)." >&2
  exit 1
}
