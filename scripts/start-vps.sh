#!/usr/bin/env bash
# Start ALL Kaithi services in parallel with one Docker command.
# Usage:  ./scripts/start-vps.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DC="docker-compose"
if docker compose version >/dev/null 2>&1; then
  DC="docker compose"
fi

# Stop host-level Next.js if it was used before (avoid port 3000 conflict)
systemctl stop kaithi-web.service 2>/dev/null || true

echo "→ Building and starting postgres, redis, api, worker, beat, frontend..."
$DC up -d --build

echo "→ Running database migrations..."
$DC exec -T api alembic -c /app/alembic.ini upgrade head 2>/dev/null || \
  echo "  (Alembic skipped — API may still be starting)"

echo "→ Waiting for services..."
for i in $(seq 1 40); do
  api_ok=0
  web_ok=0
  curl -sf http://127.0.0.1:8000/health >/dev/null 2>&1 && api_ok=1
  curl -sf http://127.0.0.1:3000/ >/dev/null 2>&1 && web_ok=1
  if [ "$api_ok" -eq 1 ] && [ "$web_ok" -eq 1 ]; then
    echo "  All services ready"
    break
  fi
  sleep 3
done

echo ""
$DC ps
echo ""
echo "App:     http://127.0.0.1:3000"
echo "API:     http://127.0.0.1:8000/health"
echo "Logs:    $DC logs -f"
echo "Stop:    ./scripts/stop-vps.sh"
