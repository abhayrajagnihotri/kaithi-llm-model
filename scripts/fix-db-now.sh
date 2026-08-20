#!/usr/bin/env bash
# Emergency fix for recurring login/signup/session 500s (PostgreSQL password drift).
# Usage: ./scripts/fix-db-now.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DC="docker-compose"
if docker compose version >/dev/null 2>&1; then
  DC="docker compose"
fi

uses_external_db() {
  grep -qE '^DATABASE_URL=.*aivencloud\.com|^DATABASE_URL=.*aiven\.io' .env 2>/dev/null
}

echo "════════════════════════════════════════════════════════"
echo "  Kaithi — fix PostgreSQL auth (login/signup/session 500s)"
echo "════════════════════════════════════════════════════════"

bash "$ROOT/scripts/ensure-postgres-credentials.sh"

if uses_external_db; then
  echo "→ Recreating app services with DATABASE_URL from .env..."
  $DC up -d --force-recreate api worker beat frontend
else
  echo "→ Recreating postgres and app services with fresh env..."
  $DC --profile local-db up -d --force-recreate postgres
  bash "$ROOT/scripts/ensure-postgres-credentials.sh"
  $DC up -d --force-recreate api worker beat frontend
fi

echo "→ Waiting for services..."
for i in $(seq 1 30); do
  if curl -sf http://127.0.0.1:3000/api/health/db >/dev/null 2>&1 \
    && curl -sf http://127.0.0.1:8000/health >/dev/null 2>&1; then
    echo "  OK — frontend DB + API healthy (${i}/30)"
    exit 0
  fi
  sleep 2
done

echo "WARNING: Timed out — check:"
echo "  curl -s http://127.0.0.1:3000/api/health/db"
echo "  curl -s http://127.0.0.1:8000/health"
echo "  $DC logs --tail=40 frontend api postgres db-password-sync"
exit 1
