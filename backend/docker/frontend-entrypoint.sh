#!/bin/sh
set -e

if [ -z "${DATABASE_URL:-}" ]; then
  echo "ERROR: DATABASE_URL is not set — signup/login will fail."
  exit 1
fi

if [ -z "${AUTH_SECRET:-}" ] || [ "${#AUTH_SECRET}" -lt 16 ]; then
  echo "ERROR: AUTH_SECRET is missing or too short (min 16 chars) — login will fail."
  echo "       Set AUTH_SECRET in .env and recreate the frontend container."
  exit 1
fi

case "$DATABASE_URL" in
  *"@localhost:"*|*"@127.0.0.1:"*)
    echo "ERROR: DATABASE_URL points at localhost inside the frontend container."
    echo "       Use postgres:5432 (Docker Compose sets this automatically)."
    exit 1
    ;;
esac

if command -v nc >/dev/null 2>&1; then
  echo "→ Waiting for PostgreSQL at postgres:5432..."
  for _ in $(seq 1 30); do
    if nc -z postgres 5432 2>/dev/null; then
      break
    fi
    sleep 1
  done
fi

echo "→ Verifying PostgreSQL credentials..."
if ! node <<'NODE'
const { Client } = require("pg");

(async () => {
  const client = new Client({ connectionString: process.env.DATABASE_URL });
  try {
    await client.connect();
    await client.end();
  } catch (err) {
    console.error(err instanceof Error ? err.message : err);
    process.exit(1);
  }
})();
NODE
then
  echo "ERROR: DATABASE_URL password does not match PostgreSQL."
  echo "       On the VPS run: ./scripts/ensure-postgres-credentials.sh"
  echo "       Then: docker compose up -d --force-recreate frontend"
  exit 1
fi

echo "→ Starting Next.js on ${HOSTNAME:-0.0.0.0}:${PORT:-3000}..."
exec node server.js
