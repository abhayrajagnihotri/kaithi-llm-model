"""Add Google Cloud GPU provider seed row.

Revision ID: 019_google_cloud_provider
Revises: 018_upload_scoring
"""

from __future__ import annotations

import uuid

from alembic import op
import sqlalchemy as sa

revision = "019_google_cloud_provider"
down_revision = "018_upload_scoring"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    exists = conn.execute(
        sa.text("SELECT 1 FROM cloud_providers WHERE provider_name = 'google_cloud'")
    ).first()
    if exists is None:
        conn.execute(
            sa.text(
                """
                INSERT INTO cloud_providers (id, provider_name, status, created_at, updated_at)
                VALUES (:id, 'google_cloud', 'INACTIVE', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                """
            ),
            {"id": str(uuid.uuid4())},
        )


def downgrade() -> None:
    conn = op.get_bind()
    provider = conn.execute(
        sa.text("SELECT id FROM cloud_providers WHERE provider_name = 'google_cloud'")
    ).first()
    if provider is None:
        return
    provider_id = provider[0]
    conn.execute(
        sa.text("DELETE FROM gpu_catalog WHERE provider_id = :provider_id"),
        {"provider_id": provider_id},
    )
    conn.execute(
        sa.text("DELETE FROM cloud_providers WHERE id = :provider_id"),
        {"provider_id": provider_id},
    )
