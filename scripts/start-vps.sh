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

uses_external_db() {
  local url="${DATABASE_URL:-}"
  if [ -z "$url" ] && [ -f .env ]; then
    url="$(grep -E '^DATABASE_URL=' .env | head -1 | cut -d= -f2- | tr -d ' \"' || true)"
  fi
  case "$url" in
    *aivencloud.com*|*aiven.io*) return 0 ;;
    *) return 1 ;;
  esac
}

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
  if uses_external_db; then
    curl -sf http://127.0.0.1:3000/api/health/db >/dev/null 2>&1
    return $?
  fi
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

echo "→ Building all app images (api, worker, beat, frontend)..."
BUILD_FLAGS=()
if [ "${REBUILD_NO_CACHE:-}" = "1" ]; then
  BUILD_FLAGS+=(--no-cache)
  echo "  REBUILD_NO_CACHE=1 — rebuilding without Docker layer cache"
fi
$DC build "${BUILD_FLAGS[@]}" api frontend

if [ -d .git ]; then
  echo "  Git commit: $(git log -1 --oneline 2>/dev/null || echo 'unknown')"
fi

echo "→ Ensuring PostgreSQL credentials..."
bash "$ROOT/scripts/ensure-postgres-credentials.sh"

echo "→ Starting redis..."
$DC up -d redis

if uses_external_db; then
  echo "→ Using Aiven PostgreSQL (skipping local postgres wait)"
else
  echo "→ Waiting for PostgreSQL..."
  wait_for_postgres || true
fi

echo "→ Running database bootstrap (db-init)..."
if ! $DC run --rm --no-deps db-init; then
  echo "  WARNING: db-init failed — API may not start. Check: $DC logs db-init"
fi

echo "→ Starting API, worker, beat..."
$DC up -d --force-recreate api worker beat

echo "→ Waiting for API container..."
wait_for_container api 45 || true

echo "→ Running database migrations..."
echo "  Alembic (backend schema)..."
"$ROOT/scripts/migrate-vps.sh" 2>/dev/null || \
$DC exec -T api alembic -c /app/alembic.ini upgrade head 2>/dev/null || \
  echo "  (Alembic skipped — retry: ./scripts/migrate-vps.sh)"

echo "  Prisma (users table)..."
$DC build migrate
if $DC run --rm --no-deps migrate \
  npx prisma migrate deploy --schema=./prisma/schema.prisma 2>/dev/null; then
  echo "  Prisma migrations applied"
elif users_table_exists; then
  echo "  users table already exists — skipping Prisma migrate"
else
  run_prisma_migrate || echo "  (Prisma migrate failed — check: $DC logs postgres)"
fi

if users_table_exists; then
  echo "  users table ready"
else
  echo "  WARNING: users table still missing after Prisma migrate"
fi

echo "→ Re-syncing PostgreSQL credentials before frontend boot..."
bash "$ROOT/scripts/ensure-postgres-credentials.sh"

echo "→ Recreating frontend container..."
$DC up -d --force-recreate --no-deps frontend

echo "→ Waiting for frontend and API (up to 60s)..."
ready=false
for i in $(seq 1 30); do
  frontend_ok=false
  api_ok=false
  curl -sf http://127.0.0.1:3000/api/health/db >/dev/null 2>&1 && frontend_ok=true
  curl -sf http://127.0.0.1:8000/health >/dev/null 2>&1 && api_ok=true
  if [ "$frontend_ok" = true ] && [ "$api_ok" = true ]; then
    echo "  Frontend DB + API ready (${i}/30)"
    ready=true
    break
  fi
  if [ "$frontend_ok" = true ]; then
    echo "  Frontend DB OK — still waiting for API (${i}/30)"
  elif curl -sf http://127.0.0.1:3000/ >/dev/null 2>&1; then
    echo "  Frontend up but DB auth failed — run ./scripts/fix-db-now.sh (${i}/30)"
  elif [ "$api_ok" = true ]; then
    echo "  API ready — still waiting for frontend DB (${i}/30)"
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
echo "  Production URL (Caddy HTTPS):"
echo "  ${APP_URL:-https://kaithi-ai.eduyogi.co}"
echo ""
echo "  Local Docker (Caddy upstream):"
echo "  Frontend: http://127.0.0.1:3000"
echo "  API:      http://127.0.0.1:8000/health"
echo ""
echo "  Install/reload Caddy: sudo ./scripts/install-caddy.sh"
echo "  See: backend/deployment/DEPLOYMENT.md"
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
