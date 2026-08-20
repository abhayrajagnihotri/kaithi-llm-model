#!/usr/bin/env bash
# Stop ALL Kaithi Docker services (data volumes kept).
# Usage:  ./scripts/stop-vps.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DC="docker-compose"
if docker compose version >/dev/null 2>&1; then
  DC="docker compose"
fi

echo "→ Stopping all containers..."
$DC down

echo "Done. Data preserved in Docker volume 'postgres_data' and ./data/storage/"
