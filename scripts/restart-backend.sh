#!/usr/bin/env bash
# Restart FastAPI + Celery without rebuilding frontend images.
# Use when login works but /health or dataset APIs fail.
#
# Usage: ./scripts/restart-backend.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DC="docker-compose"
if docker compose version >/dev/null 2>&1; then
  DC="docker compose"
fi

echo "→ Ensuring PostgreSQL credentials..."
bash "$ROOT/scripts/ensure-postgres-credentials.sh"

echo "→ Rebuilding API image (picks up requirements-api.txt changes)..."
$DC build api

echo "→ Running db-init (migrations)..."
if ! $DC run --rm --no-deps db-init; then
  echo "  WARNING: db-init failed — check: $DC logs db-init"
fi

echo "→ Verifying API imports inside container..."
if ! $DC run --rm --no-deps api python -c "from src.api.main import app; print('API import OK')"; then
  echo "  ERROR: API failed to import — run: $DC logs api --tail=80"
  exit 1
fi

echo "→ Starting API, worker, beat..."
$DC up -d --force-recreate api worker beat

echo "→ Waiting for API /health..."
for i in $(seq 1 30); do
  if curl -sf http://127.0.0.1:8000/health >/dev/null 2>&1; then
    echo "  API ready (${i}/30)"
    exit 0
  fi
  sleep 2
done

echo "  WARNING: API still not responding — run: $DC logs api --tail=80"
$DC logs api --tail=40 2>/dev/null || true
exit 1
