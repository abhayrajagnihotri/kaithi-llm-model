"""Bootstrap Prisma user tables when Alembic has already populated the database."""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

import psycopg


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return url


def _users_table_exists(conn: psycopg.Connection) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name = 'users'
            """
        )
        return cur.fetchone() is not None


def _prisma_migration_applied(conn: psycopg.Connection) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name = '_prisma_migrations'
            """
        )
        if cur.fetchone() is None:
            return False
        cur.execute(
            """
            SELECT 1
            FROM "_prisma_migrations"
            WHERE migration_name = '20250612000000_init'
            """
        )
        return cur.fetchone() is not None


def _mark_prisma_migration_applied(conn: psycopg.Connection) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS "_prisma_migrations" (
                id VARCHAR(36) PRIMARY KEY,
                checksum VARCHAR(64) NOT NULL,
                finished_at TIMESTAMPTZ,
                migration_name VARCHAR(255) NOT NULL,
                logs TEXT,
                rolled_back_at TIMESTAMPTZ,
                started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                applied_steps_count INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        cur.execute(
            """
            INSERT INTO "_prisma_migrations" (
                id, checksum, finished_at, migration_name, applied_steps_count
            )
            SELECT %s, 'manual-baseline', now(), '20250612000000_init', 1
            WHERE NOT EXISTS (
                SELECT 1 FROM "_prisma_migrations"
                WHERE migration_name = '20250612000000_init'
            )
            """,
            (str(uuid.uuid4()),),
        )
    conn.commit()


def main() -> int:
    migration_sql = Path(
        "/app/web/prisma/migrations/20250612000000_init/migration.sql"
    )
    if not migration_sql.is_file():
        print(f"ERROR: Prisma migration SQL not found at {migration_sql}", file=sys.stderr)
        return 1

    url = _database_url()
    with psycopg.connect(url) as conn:
        if _users_table_exists(conn):
            print("→ users table already exists")
            if not _prisma_migration_applied(conn):
                print("→ Marking Prisma migration as applied")
                _mark_prisma_migration_applied(conn)
            return 0

        print("→ Applying Prisma users schema via SQL")
        sql = migration_sql.read_text()
        with conn.cursor() as cur:
            cur.execute(sql)
        conn.commit()
        _mark_prisma_migration_applied(conn)
        print("→ Prisma users schema ready")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
