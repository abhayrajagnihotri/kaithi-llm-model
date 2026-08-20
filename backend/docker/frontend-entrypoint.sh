#!/bin/sh
set -e

if [ -z "${DATABASE_URL:-}" ]; then
  echo "ERROR: DATABASE_URL is not set — signup/login will fail."
  echo "       Set DATABASE_URL in .env (Aiven PostgreSQL service URI)."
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
    echo "       Use your Aiven host (or postgres:5432 with --profile local-db)."
    exit 1
    ;;
esac

# Prisma expects schema=public; append without breaking existing query params.
case "$DATABASE_URL" in
  *schema=*)
    ;;
  *\?*)
    export DATABASE_URL="${DATABASE_URL}&schema=public"
    ;;
  *)
    export DATABASE_URL="${DATABASE_URL}?schema=public"
    ;;
esac

echo "→ Verifying PostgreSQL credentials..."
verified=false
for attempt in $(seq 1 30); do
  if node <<'NODE'
const { Client } = require("pg");

function pgClientConfig(connectionString) {
  const useSsl =
    connectionString.includes("aivencloud.com") ||
    connectionString.includes("aiven.io") ||
    /sslmode=require/i.test(connectionString);

  if (!useSsl) {
    return { connectionString };
  }

  const cleaned = connectionString
    .replace(/([?&])sslmode=[^&]*/gi, "$1")
    .replace(/\?&/, "?")
    .replace(/[?&]$/, "");

  return {
    connectionString: cleaned,
    ssl: { rejectUnauthorized: false },
  };
}

(async () => {
  const client = new Client(pgClientConfig(process.env.DATABASE_URL));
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
    verified=true
    break
  fi
  echo "→ DB auth failed (attempt ${attempt}/30), retrying in 2s..."
  sleep 2
done

if [ "$verified" != "true" ]; then
  echo "ERROR: Could not connect to PostgreSQL after 30 attempts."
  echo "       Check DATABASE_URL in .env (Aiven password, sslmode=require)."
  exit 1
fi

echo "→ Starting Next.js on ${HOSTNAME:-0.0.0.0}:${PORT:-3000}..."
exec node server.js
