#!/usr/bin/env bash
# FinanceOS bijwerken (Mac, productie of test) – veilig en herhaalbaar:
#  1. weigert bij lokale wijzigingen in de repository;
#  2. maakt een versleutelde back-up als de stack draait (niet in de testomgeving);
#  3. haalt de nieuwe code op: de huidige branch (fast-forward) of de opgegeven branch/tag;
#  4. bouwt en start de stack opnieuw (migraties lopen automatisch) en controleert de health.
# Gebruik:
#   ./scripts/update.sh            huidige branch bijwerken (productie: main)
#   ./scripts/update.sh <ref>      bv. een branch om eerst in de testomgeving te proberen
# Productie (FINANCEOS_ENV=production) volgt enkel main of een tag, nooit een werkbranch.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
REF="${1:-}"

get() { grep -E "^$1=" .env 2>/dev/null | tail -n1 | cut -d= -f2- || true; }
ENVIRONMENT="$(get FINANCEOS_ENV | grep . || echo development)"

if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
  echo "Er zijn lokale wijzigingen in de repository; zet die eerst opzij (git stash)." >&2
  exit 1
fi
if [[ -n "$REF" && ! "$REF" =~ ^[A-Za-z0-9._/-]+$ ]]; then
  echo "Ongeldige branch- of tagnaam." >&2
  exit 1
fi

echo "==> Omgeving: $ENVIRONMENT"
if [[ "$ENVIRONMENT" != test ]] && docker compose ps --status running --services 2>/dev/null | grep -qx backend; then
  echo "==> Back-up vóór de update"
  docker compose exec -T backend python -m app.cli backup || {
    echo "Back-up mislukt; update gestopt (zet FINANCEOS_BACKUP_PASSPHRASE in .env)." >&2
    exit 1
  }
fi

echo "==> Code ophalen"
git fetch --tags origin
if [[ -n "$REF" ]]; then
  if [[ "$ENVIRONMENT" == production && "$REF" != main ]] && ! git rev-parse -q --verify "refs/tags/$REF" >/dev/null; then
    echo "Productie volgt enkel main of een tag; probeer '$REF' eerst in de testomgeving." >&2
    exit 1
  fi
  if git rev-parse -q --verify "refs/tags/$REF" >/dev/null; then
    git checkout -q --detach "refs/tags/$REF"
  else
    git fetch origin "$REF"
    git checkout -q -B "$REF" FETCH_HEAD
  fi
else
  BRANCH="$(git rev-parse --abbrev-ref HEAD)"
  if [[ "$ENVIRONMENT" == production && "$BRANCH" != main ]]; then
    echo "Productie staat op '$BRANCH' in plaats van main; gebruik ./scripts/update.sh main." >&2
    exit 1
  fi
  if [[ "$BRANCH" == HEAD ]]; then
    echo "Geen branch actief (tag?); geef een branch of tag op." >&2
    exit 1
  fi
  git pull --ff-only origin "$BRANCH"
fi
echo "    nu op $(git log -1 --format='%h %s')"

# shellcheck source=check-proxy-network.sh
source "$(dirname "$0")/check-proxy-network.sh"
check_proxy_network

echo "==> Stack bouwen en starten"
docker compose up -d --build --wait
docker compose ps

PORT="$(get FINANCEOS_BACKEND_PORT | grep . || echo 8000)"
if command -v curl >/dev/null 2>&1; then
  curl -fsS "http://127.0.0.1:$PORT/health/ready" >/dev/null && echo "==> Health OK"
fi
docker image prune -f >/dev/null 2>&1 || true
