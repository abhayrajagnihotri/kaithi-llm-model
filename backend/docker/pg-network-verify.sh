#!/bin/sh
# Verify PostgreSQL accepts TCP connections from the Docker network (Prisma path).
set -eu

user="${POSTGRES_USER:-postgres}"
db="${POSTGRES_DB:-kaithi_ai}"
password="${POSTGRES_PASSWORD:-postgres}"
host="${PGHOST:-postgres}"

for _ in $(seq 1 30); do
  if PGPASSWORD="$password" psql -h "$host" -U "$user" -d "$db" -tAc "SELECT 1" >/dev/null 2>&1; then
    echo "→ PostgreSQL network auth OK (${user}@${host}/${db})"
    exit 0
  fi
  sleep 1
done

echo "ERROR: PostgreSQL network auth failed for ${user}@${host}/${db}"
exit 1
