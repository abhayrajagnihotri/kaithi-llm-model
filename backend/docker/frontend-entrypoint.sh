#!/bin/sh
set -e

wait_for_postgres() {
  host="${DATABASE_HOST:-postgres}"
  port="${DATABASE_PORT:-5432}"
  echo "→ Waiting for PostgreSQL at ${host}:${port}..."
  for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
    if nc -z "$host" "$port" 2>/dev/null; then
      echo "→ PostgreSQL is reachable."
      return 0
    fi
    sleep 2
  done
  echo "ERROR: PostgreSQL not reachable after 30s."
  return 1
}

run_prisma_migrate() {
  echo "→ Running Prisma migrations (users table)..."
  for i in 1 2 3 4 5; do
    if node ./node_modules/prisma/build/index.js migrate deploy --schema=./prisma/schema.prisma; then
      echo "→ Prisma migrations complete."
      return 0
    fi
    echo "  Prisma migrate attempt ${i}/5 failed — retrying in 3s..."
    sleep 3
  done
  echo "ERROR: Prisma migrations failed. Check DATABASE_URL and postgres logs."
  return 1
}

if [ -n "${DATABASE_URL:-}" ]; then
  wait_for_postgres
  run_prisma_migrate
else
  echo "WARNING: DATABASE_URL not set — skipping Prisma migrations."
fi

echo "→ Starting Next.js on ${HOSTNAME:-0.0.0.0}:${PORT:-3000}..."
exec node server.js
