#!/usr/bin/env bash
# Keep PostgreSQL password and .env DATABASE_URL aligned with docker-compose.
#
# Why this exists:
#   POSTGRES_PASSWORD only applies when the postgres_data volume is first created.
#   After that, the password lives in the volume. Changing .env or compose does NOT
#   update it — so login/signup return 500 until ALTER USER is run again.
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
if [ -f .env ]; then
  # shellcheck disable=SC1091
  set -a
  . ./.env
  set +a
  PG_USER="${POSTGRES_USER:-postgres}"
  PG_PASSWORD="${POSTGRES_PASSWORD:-postgres}"
fi
PG_DB="${POSTGRES_DB:-kaithi_ai}"
DOCKER_DB_URL="postgresql://${PG_USER}:${PG_PASSWORD}@postgres:5432/${PG_DB}?schema=public"

fix_env_database_url() {
  if [ ! -f .env ]; then
    return 0
  fi

  local current=""
  current="$(grep -E '^DATABASE_URL=' .env 2>/dev/null | head -1 | cut -d= -f2- | tr -d ' \"' || true)"

  if [ "$current" = "$DOCKER_DB_URL" ]; then
    echo "  .env DATABASE_URL already matches Docker network credentials"
    return 0
  fi

  if [ -z "$current" ]; then
    printf '\nDATABASE_URL="%s"\n' "$DOCKER_DB_URL" >> .env
    echo "  Added DATABASE_URL to .env"
    return 0
  fi

  echo "  Fixing .env DATABASE_URL (was: ${current})"
  sed -i.bak "s|^DATABASE_URL=.*|DATABASE_URL=\"${DOCKER_DB_URL}\"|" .env
  rm -f .env.bak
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
  $DC exec -T -e PGPASSWORD="$PG_PASSWORD" postgres \
    psql -h localhost -U "$PG_USER" -d "$PG_DB" -tAc "SELECT 1" >/dev/null
}

echo "→ Ensuring PostgreSQL credentials match docker-compose (${PG_USER}/${PG_PASSWORD})..."
fix_env_database_url

echo "→ Starting postgres (entrypoint wrapper syncs password on boot)..."
$DC up -d postgres

echo "→ Waiting for PostgreSQL..."
wait_for_postgres

echo "→ Syncing PostgreSQL password in volume..."
sync_postgres_password

echo "→ Verifying password over TCP (same path Prisma uses)..."
if ! verify_password_from_network; then
  echo "ERROR: Password sync failed — Prisma would still get authentication errors."
  echo "       Try: $DC restart postgres && $0"
  exit 1
fi

echo "  PostgreSQL credentials OK."
