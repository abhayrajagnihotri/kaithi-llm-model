#!/bin/sh
# Sync postgres password to POSTGRES_PASSWORD and verify TCP auth (Prisma path).
# Mounted into the postgres container and used as the Docker healthcheck.
set -eu

user="${POSTGRES_USER:-postgres}"
db="${POSTGRES_DB:-kaithi_ai}"
password="${POSTGRES_PASSWORD:-postgres}"

if ! pg_isready -U "$user" -d "$db" >/dev/null 2>&1; then
  exit 1
fi

# Local socket auth (trust) — always works inside this container.
psql -v ON_ERROR_STOP=1 -U "$user" -d "$db" \
  -c "ALTER USER \"${user}\" WITH PASSWORD '${password}';" >/dev/null

# TCP auth — same path Prisma uses from frontend/api containers.
PGPASSWORD="$password" psql -h 127.0.0.1 -U "$user" -d "$db" -tAc "SELECT 1" >/dev/null
