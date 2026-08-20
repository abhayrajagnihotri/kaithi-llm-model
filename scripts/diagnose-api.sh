#!/usr/bin/env bash
# Diagnose why FastAPI is not responding on :8000.
# Usage: ./scripts/diagnose-api.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DC="docker-compose"
if docker compose version >/dev/null 2>&1; then
  DC="docker compose"
fi

echo "=== API diagnosis ==="
echo ""

echo "--- docker compose ps ---"
$DC ps api worker db-init postgres 2>/dev/null || $DC ps

echo ""
echo "--- API container logs (last 60 lines) ---"
$DC logs api --tail=60 2>/dev/null || echo "(no api logs — container may never have started)"

echo ""
echo "--- Import test (inside api image) ---"
if $DC run --rm --no-deps api python -c "from src.api.main import app; print('OK: src.api.main imports')" 2>&1; then
  echo "Import succeeded."
else
  echo "Import FAILED — this is usually a missing pip package (e.g. httpx)."
  echo "Fix: docker compose build api && ./scripts/restart-backend.sh"
fi

echo ""
echo "--- curl localhost:8000/health ---"
curl -sv --max-time 5 http://127.0.0.1:8000/health 2>&1 || true

echo ""
