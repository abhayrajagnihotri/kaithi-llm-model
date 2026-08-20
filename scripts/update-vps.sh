#!/usr/bin/env bash
# Pull latest code and fully redeploy frontend, backend, worker, and beat on Docker.
#
# Usage:
#   ./scripts/update-vps.sh                    # normal update
#   REBUILD_NO_CACHE=1 ./scripts/update-vps.sh # force full rebuild (no Docker cache)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "════════════════════════════════════════════════════════"
echo "  Kaithi VPS — full Docker update (frontend + backend)"
echo "════════════════════════════════════════════════════════"

echo "→ Pulling latest from GitHub..."
git fetch origin
# VPS should always match origin/main — local edits block deploy and cause login 500s.
if ! git diff --quiet || ! git diff --cached --quiet; then
  echo "  Discarding local VPS changes (use git stash if you need them)..."
fi
git reset --hard origin/main
if [ -d .git ]; then
  echo "  Deploying commit: $(git log -1 --oneline)"
fi

if [ ! -f .env ]; then
  echo "→ Creating .env from .env.example..."
  cp .env.example .env
  echo "  Edit .env with your secrets, then re-run this script."
  exit 1
fi

# Stop host-level Next.js if it was used before (avoids port 3000 conflict)
systemctl stop kaithi-web.service 2>/dev/null || true

exec "$ROOT/scripts/start-vps.sh"
