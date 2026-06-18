#!/usr/bin/env bash
# Start Kaithi services with migrations run before the frontend boots.
# Usage:  ./scripts/start-vps.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DC="docker-compose"
if docker compose version >/dev/null 2>&1; then
  DC="docker compose"
fi

# Detect public IP for .env hints (best effort)
PUBLIC_IP="$(curl -sf --max-time 2 ifconfig.me 2>/dev/null || curl -sf --max-time 2 icanhazip.com 2>/dev/null || true)"

# Stop host-level Next.js if it was used before (avoid port 3000 conflict)
systemctl stop kaithi-web.service 2>/dev/null || true

wait_for_postgres() {
  for i in $(seq 1 30); do
    if $DC exec -T postgres pg_isready -U postgres -d kaithi_ai >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done
  echo "  WARNING: PostgreSQL not ready after 30s — migrations may fail"
  return 1
}

wait_for_container() {
  local service=$1
  local max="${2:-45}"
  for i in $(seq 1 "$max"); do
    if $DC exec -T "$service" true >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done
  echo "  WARNING: ${service} container not ready after ${max}s"
  return 1
}

users_table_exists() {
  $DC exec -T postgres psql -U postgres -d kaithi_ai -tAc \
    "SELECT 1 FROM information_schema.tables WHERE table_name='users'" 2>/dev/null | grep -q 1
}

apply_users_schema() {
  local migration_sql="$ROOT/web/prisma/migrations/20250612000000_init/migration.sql"
  if [ ! -f "$migration_sql" ]; then
    echo "  ERROR: migration SQL not found at $migration_sql"
    return 1
  fi
  echo "  Applying users schema via SQL (Alembic tables already in DB)..."
  $DC exec -T postgres psql -U postgres -d kaithi_ai -v ON_ERROR_STOP=1 \
    < "$migration_sql"
  $DC run --rm --no-deps migrate \
    npx prisma migrate resolve --applied 20250612000000_init --schema=./prisma/schema.prisma \
    >/dev/null 2>&1 || true
}

run_prisma_migrate() {
  $DC build migrate
  if $DC run --rm --no-deps migrate \
    npx prisma migrate deploy --schema=./prisma/schema.prisma; then
    return 0
  fi
  apply_users_schema
}

echo "→ Building images..."
$DC build api worker beat frontend

echo "→ Starting postgres and redis..."
$DC up -d postgres redis

echo "→ Waiting for PostgreSQL..."
wait_for_postgres || true

echo "→ Syncing PostgreSQL password for Docker services..."
$DC exec -T postgres psql -U postgres -d kaithi_ai -c \
  "ALTER USER postgres WITH PASSWORD 'postgres';" >/dev/null 2>&1 || \
  echo "  (password sync skipped — postgres not ready)"

echo "→ Starting api, worker, and beat..."
$DC up -d api worker beat

echo "→ Waiting for API container..."
wait_for_container api 45 || true

echo "→ Running database migrations..."
echo "  Alembic (datasets table)..."
$DC exec -T api alembic -c /app/alembic.ini upgrade head 2>/dev/null || \
  echo "  (Alembic skipped — retry: $DC exec api alembic -c /app/alembic.ini upgrade head)"

echo "  Prisma (users table)..."
if users_table_exists; then
  echo "  users table already exists — skipping Prisma migrate"
else
  run_prisma_migrate || echo "  (Prisma migrate failed — check: $DC logs postgres)"
fi

if users_table_exists; then
  echo "  users table ready"
else
  echo "  WARNING: users table still missing after Prisma migrate"
fi

echo "→ Starting frontend..."
$DC up -d frontend

echo "→ Waiting for frontend and API (up to 60s)..."
ready=false
for i in $(seq 1 30); do
  frontend_ok=false
  api_ok=false
  curl -sf http://127.0.0.1:3000/ >/dev/null 2>&1 && frontend_ok=true
  curl -sf http://127.0.0.1:8000/health >/dev/null 2>&1 && api_ok=true
  if [ "$frontend_ok" = true ] && [ "$api_ok" = true ]; then
    echo "  Frontend and API ready (${i}/30)"
    ready=true
    break
  fi
  if [ "$frontend_ok" = true ]; then
    echo "  Frontend ready — still waiting for API (${i}/30)"
  elif [ "$api_ok" = true ]; then
    echo "  API ready — still waiting for frontend (${i}/30)"
  else
    printf "  waiting... (%s/30)\n" "$i"
  fi
  sleep 2
done

if [ "$ready" = false ]; then
  echo "  WARNING: timed out — check logs: $DC logs --tail=50 frontend api"
fi

echo ""
$DC ps
echo ""

APP_URL="${NEXT_PUBLIC_APP_URL:-}"
if [ -z "$APP_URL" ] && [ -f .env ]; then
  APP_URL="$(grep -E '^NEXT_PUBLIC_APP_URL=' .env | head -1 | cut -d= -f2- | tr -d ' \"' || true)"
fi
if [ -z "$APP_URL" ] && [ -n "$PUBLIC_IP" ]; then
  APP_URL="http://${PUBLIC_IP}:3000"
fi

echo "════════════════════════════════════════════════════════"
echo "  USE THE FRONTEND URL FOR SIGNUP/LOGIN (port 3000):"
echo "  ${APP_URL:-http://YOUR_VPS_IP:3000}"
echo ""
echo "  API health (port 8000 — must be open in firewall):"
echo "  ${APP_URL%:3000}:8000/health"
echo ""
echo "  If port 8000 is unreachable from your browser, open it:"
echo "    ufw allow 3000/tcp && ufw allow 8000/tcp"
echo "  Also check DigitalOcean → Networking → Firewall"
echo "════════════════════════════════════════════════════════"
echo ""
echo "Logs:    $DC logs -f frontend"
echo "         $DC logs -f api"
echo "Stop:    ./scripts/stop-vps.sh"
echo ""
echo "→ Running verification..."
if [ -x "$ROOT/scripts/verify-vps.sh" ]; then
  bash "$ROOT/scripts/verify-vps.sh" || true
fi
