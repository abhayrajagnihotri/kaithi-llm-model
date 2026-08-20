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


def _table_exists(conn: psycopg.Connection, table_name: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name = %s
            """,
            (table_name,),
        )
        return cur.fetchone() is not None


def _users_table_exists(conn: psycopg.Connection) -> bool:
    return _table_exists(conn, "users")


def _mark_prisma_migration_applied(conn: psycopg.Connection, migration_name: str) -> None:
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
            SELECT %s, 'manual-baseline', now(), %s, 1
            WHERE NOT EXISTS (
                SELECT 1 FROM "_prisma_migrations"
                WHERE migration_name = %s
            )
            """,
            (str(uuid.uuid4()), migration_name, migration_name),
        )
    conn.commit()


def _apply_migration_sql(conn: psycopg.Connection, migration_name: str) -> None:
    migration_sql = Path(f"/app/web/prisma/migrations/{migration_name}/migration.sql")
    if not migration_sql.is_file():
        print(f"  WARNING: migration SQL not found at {migration_sql}")
        return
    print(f"→ Applying Prisma migration {migration_name}")
    with conn.cursor() as cur:
        cur.execute(migration_sql.read_text())
    conn.commit()
    _mark_prisma_migration_applied(conn, migration_name)


def main() -> int:
    migration_sql = Path(
        "/app/web/prisma/migrations/20250612000000_init/migration.sql"
    )
    if not migration_sql.is_file():
        print(f"ERROR: Prisma migration SQL not found at {migration_sql}", file=sys.stderr)
        return 1

    url = _database_url()
    with psycopg.connect(url) as conn:
        if not _users_table_exists(conn):
            print("→ Applying Prisma users schema via SQL")
            _apply_migration_sql(conn, "20250612000000_init")
            print("→ Prisma users schema ready")
        else:
            print("→ users table already exists")
            _mark_prisma_migration_applied(conn, "20250612000000_init")

        if not _table_exists(conn, "role_change_audits"):
            _apply_migration_sql(conn, "20250622000000_role_change_audit")
            print("→ role_change_audits table ready")
        else:
            print("→ role_change_audits table already exists")
            _mark_prisma_migration_applied(conn, "20250622000000_role_change_audit")

        return 0


if __name__ == "__main__":
    raise SystemExit(main())
