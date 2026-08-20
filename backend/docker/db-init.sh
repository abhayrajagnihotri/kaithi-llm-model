#!/bin/sh
set -e

echo "→ Running Alembic migrations..."
# Postgres password is synced automatically on every postgres container start
# (see backend/docker/postgres-entrypoint-wrapper.sh).
alembic -c /app/alembic.ini upgrade head

echo "→ Ensuring Prisma user tables..."
python3 /app/backend/docker/bootstrap_db.py
