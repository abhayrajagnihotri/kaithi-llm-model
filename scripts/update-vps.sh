#!/usr/bin/env bash
# Pull latest code, fix common VPS .env issues, rebuild, and restart all services.
# Usage:  ./scripts/update-vps.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DOCKER_DB_URL='postgresql://postgres:postgres@postgres:5432/kaithi_ai?schema=public'

echo "→ Pulling latest from GitHub..."
git fetch origin
git pull origin main

if [ -f .env ]; then
  if grep -qE '^DATABASE_URL=.*@(localhost|127\.0\.0\.1):' .env 2>/dev/null; then
    echo "→ Fixing DATABASE_URL in .env (was localhost — breaks signup in Docker)"
    if grep -q '^DATABASE_URL=' .env; then
      sed -i "s|^DATABASE_URL=.*|DATABASE_URL=\"${DOCKER_DB_URL}\"|" .env
    else
      printf '\nDATABASE_URL="%s"\n' "$DOCKER_DB_URL" >> .env
    fi
  fi
else
  echo "→ Creating .env from .env.example..."
  cp .env.example .env
  echo "  Edit .env with your secrets, then re-run this script."
  exit 1
fi

exec "$ROOT/scripts/start-vps.sh"
