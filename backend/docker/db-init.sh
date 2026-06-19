#!/bin/sh
set -e

echo "→ Running Alembic migrations..."
alembic -c /app/alembic.ini upgrade head

echo "→ Ensuring Prisma user tables..."
python3 /app/backend/docker/bootstrap_db.py
