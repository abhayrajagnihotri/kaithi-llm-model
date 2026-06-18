#!/usr/bin/env bash
# Pull latest code and fully redeploy frontend, backend, worker, and beat on Docker.
#
# Usage:
#   ./scripts/update-vps.sh                    # normal update
#   REBUILD_NO_CACHE=1 ./scripts/update-vps.sh # force full rebuild (no Docker cache)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DOCKER_DB_URL='postgresql://postgres:postgres@postgres:5432/kaithi_ai?schema=public'

echo "════════════════════════════════════════════════════════"
echo "  Kaithi VPS — full Docker update (frontend + backend)"
echo "════════════════════════════════════════════════════════"

echo "→ Pulling latest from GitHub..."
git fetch origin
git pull origin main
if [ -d .git ]; then
  echo "  Deploying commit: $(git log -1 --oneline)"
fi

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

# Stop host-level Next.js if it was used before (avoids port 3000 conflict)
systemctl stop kaithi-web.service 2>/dev/null || true

exec "$ROOT/scripts/start-vps.sh"
