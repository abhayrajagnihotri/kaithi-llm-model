#!/usr/bin/env bash
# Align PostgreSQL credentials with docker-compose.
#
# External (Aiven): DATABASE_URL in .env is the source of truth — no local sync.
# Local Docker: POSTGRES_PASSWORD in .env + --profile local-db for postgres service.
#
# Usage: ./scripts/ensure-postgres-credentials.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DC="docker-compose"
if docker compose version >/dev/null 2>&1; then
  DC="docker compose"
fi

PG_USER="${POSTGRES_USER:-postgres}"
PG_PASSWORD="${POSTGRES_PASSWORD:-postgres}"
DATABASE_URL="${DATABASE_URL:-}"
if [ -f .env ]; then
  # shellcheck disable=SC1091
  set -a
  . ./.env
  set +a
  PG_USER="${POSTGRES_USER:-postgres}"
  PG_PASSWORD="${POSTGRES_PASSWORD:-postgres}"
  DATABASE_URL="${DATABASE_URL:-}"
fi
PG_DB="${POSTGRES_DB:-kaithi_ai}"

uses_external_db() {
  case "$DATABASE_URL" in
    *aivencloud.com*|*aiven.io*)
      return 0
      ;;
    *)
      return 1
      ;;
  esac
}

wait_for_postgres() {
  for _ in $(seq 1 60); do
    if $DC exec -T postgres pg_isready -U "$PG_USER" -d "$PG_DB" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done
  echo "ERROR: PostgreSQL not ready after 60s"
  return 1
}

sync_postgres_password() {
  $DC exec -T postgres psql -v ON_ERROR_STOP=1 -U "$PG_USER" -d "$PG_DB" \
    -c "ALTER USER \"${PG_USER}\" WITH PASSWORD '${PG_PASSWORD}';"
}

verify_password_from_network() {
  $DC run --rm --no-deps --profile local-db db-password-sync >/dev/null 2>&1
}

if uses_external_db; then
  echo "→ Using external PostgreSQL (DATABASE_URL in .env)"
  if [ -z "$DATABASE_URL" ]; then
    echo "ERROR: DATABASE_URL is empty — set it in .env"
    exit 1
  fi
  echo "  Skipping local postgres password sync."
  exit 0
fi

echo "→ Ensuring local Docker PostgreSQL credentials (${PG_USER})..."
echo "  Tip: set DATABASE_URL to Aiven URI in .env to use managed Postgres instead."

echo "→ Starting postgres (entrypoint + healthcheck sync password on every boot)..."
$DC --profile local-db up -d postgres

echo "→ Waiting for PostgreSQL..."
wait_for_postgres

echo "→ Syncing PostgreSQL password in volume..."
sync_postgres_password

echo "→ Verifying network auth (same path Prisma uses)..."
if ! verify_password_from_network; then
  echo "ERROR: Network auth check failed — run: $DC --profile local-db up -d --force-recreate postgres && $0"
  exit 1
fi

echo "  PostgreSQL credentials OK."
