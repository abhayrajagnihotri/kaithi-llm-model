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

  for _ in $(seq 1 90); do
    if pg_isready -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-postgres}" >/dev/null 2>&1; then
      if sync_postgres_password; then
        break
      fi
      echo "→ Password sync retry..."
    fi
    sleep 1
  done

  wait "$entry_pid"
else
  exec /usr/local/bin/docker-entrypoint.sh "$@"
fi
