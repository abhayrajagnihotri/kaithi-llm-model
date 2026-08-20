#!/usr/bin/env bash
# Run Alembic migrations on the VPS without rebuilding Docker images.
# New migration files are bind-mounted from ./backend/alembic/versions.
#
# Usage: ./scripts/migrate-vps.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DC="docker compose"
if ! docker compose version >/dev/null 2>&1; then
  DC="docker-compose"
fi

echo "→ Current revision:"
$DC exec -T api alembic -c /app/alembic.ini current || true

echo "→ Upgrading to head..."
$DC exec -T api alembic -c /app/alembic.ini upgrade head

echo "→ Done:"
$DC exec -T api alembic -c /app/alembic.ini current
