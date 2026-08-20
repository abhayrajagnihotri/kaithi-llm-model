#!/usr/bin/env bash
# Open Prisma Studio on port 5555 (view users / dataset_entries in the DB).
# Usage:  ./scripts/prisma-studio.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DC="docker-compose"
if docker compose version >/dev/null 2>&1; then
  DC="docker compose"
fi

DB_URL="postgresql://postgres:postgres@postgres:5432/kaithi_ai?schema=public"

echo "→ Ensuring PostgreSQL is running..."
$DC up -d postgres

echo "→ Syncing postgres password for Docker clients..."
for i in $(seq 1 20); do
  if $DC exec -T postgres pg_isready -U postgres -d kaithi_ai >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
$DC exec -T postgres psql -U postgres -d kaithi_ai -c \
  "ALTER USER postgres WITH PASSWORD 'postgres';" >/dev/null

echo "→ Starting Prisma Studio on http://0.0.0.0:5555"
echo "   Open in browser: http://YOUR_VPS_IP:5555"
echo "   Stop with Ctrl+C"
echo ""

exec $DC run --rm --no-deps \
  -p 5555:5555 \
  -e "DATABASE_URL=${DB_URL}" \
  migrate \
  npx prisma studio --schema=./prisma/schema.prisma --port 5555 --hostname 0.0.0.0 --browser none
