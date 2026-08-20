#!/bin/sh
# Start PostgreSQL and sync POSTGRES_PASSWORD on every boot (volume password drift fix).
set -eu

user="${POSTGRES_USER:-postgres}"
db="${POSTGRES_DB:-kaithi_ai}"
password="${POSTGRES_PASSWORD:-postgres}"

sync_password() {
  psql -v ON_ERROR_STOP=1 -U "$user" -d "$db" \
    -c "ALTER USER \"${user}\" WITH PASSWORD '${password}';"
  PGPASSWORD="$password" psql -h 127.0.0.1 -U "$user" -d "$db" -tAc "SELECT 1" >/dev/null
  echo "→ PostgreSQL password synced (${user}@${db})."
}

if [ "${1:-}" = "postgres" ]; then
  /usr/local/bin/docker-entrypoint.sh "$@" &
  entry_pid=$!

  synced=false
  for _ in $(seq 1 90); do
    if pg_isready -U "$user" -d "$db" >/dev/null 2>&1; then
      if sync_password; then
        synced=true
        break
      fi
      echo "→ Password sync retry..."
    fi
    sleep 1
  done

  if [ "$synced" != "true" ]; then
    echo "ERROR: PostgreSQL password sync failed after 90s."
    kill "$entry_pid" 2>/dev/null || true
    wait "$entry_pid" 2>/dev/null || true
    exit 1
  fi

  wait "$entry_pid"
else
  exec /usr/local/bin/docker-entrypoint.sh "$@"
fi
