#!/usr/bin/env bash
# Ensure Docker clients can connect with postgres:postgres (fixes recurring P1000 errors).
# Usage:  ./scripts/sync-postgres-password.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DC="docker-compose"
if docker compose version >/dev/null 2>&1; then
  DC="docker compose"
fi

$DC up -d postgres

for i in $(seq 1 30); do
  if $DC exec -T postgres pg_isready -U postgres -d kaithi_ai >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

$DC exec -T postgres psql -U postgres -d kaithi_ai -c \
  "ALTER USER postgres WITH PASSWORD 'postgres';"

echo "PostgreSQL password synced to match docker-compose (postgres/postgres)."
