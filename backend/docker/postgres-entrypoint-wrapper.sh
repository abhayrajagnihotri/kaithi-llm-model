#!/bin/sh
# Ensures POSTGRES_PASSWORD matches docker-compose on every container start.
# Fixes recurring login/signup 500s when the volume password drifts from postgres:postgres.
set -eu

sync_postgres_password() {
  user="${POSTGRES_USER:-postgres}"
  db="${POSTGRES_DB:-postgres}"
  password="${POSTGRES_PASSWORD:-postgres}"

  psql -v ON_ERROR_STOP=1 --username "$user" --dbname "$db" \
    -c "ALTER USER \"${user}\" WITH PASSWORD '${password}';"
  echo "→ PostgreSQL password synced for Docker network clients (${user})."
}

if [ "${1:-}" = "postgres" ]; then
  /usr/local/bin/docker-entrypoint.sh "$@" &
  entry_pid=$!

  synced=false
  for _ in $(seq 1 90); do
    if pg_isready -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-postgres}" >/dev/null 2>&1; then
      if sync_postgres_password; then
        synced=true
        break
      fi
      echo "→ Password sync retry..."
    fi
    sleep 1
  done

  if [ "$synced" != "true" ]; then
    echo "ERROR: PostgreSQL password sync failed after 90s — login/signup will return 500."
    kill "$entry_pid" 2>/dev/null || true
    wait "$entry_pid" 2>/dev/null || true
    exit 1
  fi

  wait "$entry_pid"
else
  exec /usr/local/bin/docker-entrypoint.sh "$@"
fi
