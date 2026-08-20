"""Add Google Cloud CPU catalog seed entries.

Revision ID: 021_gcp_cpu_catalog
Revises: 020_gpu_compute_category
"""

from __future__ import annotations

import uuid

from alembic import op
import sqlalchemy as sa

revision = "021_gcp_cpu_catalog"
down_revision = "020_gpu_compute_category"
branch_labels = None
depends_on = None

_CPU_ENTRIES = (
    {
        "gpu_name": "CPU (Free Tier)",
        "instance_type": "e2-micro",
        "external_sku_id": "e2-micro",
        "vram_gb": 0.0,
        "cpu_cores": 2,
        "ram_gb": 1.0,
        "region": "us-central1",
        "hourly_cost": 0.0,
        "category": "CPU_FREE_TIER",
        "free_tier_eligible": True,
        "metadata_json": '{"compute_family": "e2", "tier": "free_tier", "zone": "us-central1-a"}',
    },
    {
        "gpu_name": "CPU (Paid)",
        "instance_type": "e2-small",
        "external_sku_id": "e2-small",
        "vram_gb": 0.0,
        "cpu_cores": 2,
        "ram_gb": 2.0,
        "region": "us-central1",
        "hourly_cost": 0.0168,
        "category": "CPU_PAID",
        "free_tier_eligible": False,
        "metadata_json": '{"compute_family": "e2", "tier": "low_cost", "zone": "us-central1-a"}',
    },
)


def upgrade() -> None:
    conn = op.get_bind()
    provider = conn.execute(
        sa.text("SELECT id FROM cloud_providers WHERE provider_name = 'google_cloud'")
    ).first()
    if provider is None:
        return

    provider_id = provider[0]
    for entry in _CPU_ENTRIES:
        exists = conn.execute(
            sa.text(
                """
                SELECT 1 FROM gpu_catalog
                WHERE provider_id = :provider_id
                  AND instance_type = :instance_type
                  AND region = :region
                """
            ),
            {
                "provider_id": provider_id,
                "instance_type": entry["instance_type"],
                "region": entry["region"],
            },
        ).first()
        if exists is not None:
            continue

        conn.execute(
            sa.text(
                """
                INSERT INTO gpu_catalog (
                    id, provider_id, gpu_name, instance_type, external_sku_id,
                    vram_gb, cpu_cores, ram_gb, region, hourly_cost,
                    category, free_tier_eligible, availability, metadata_json
                ) VALUES (
                    :id, :provider_id, :gpu_name, :instance_type, :external_sku_id,
                    :vram_gb, :cpu_cores, :ram_gb, :region, :hourly_cost,
                    :category, :free_tier_eligible, :availability, :metadata_json
                )
                """
            ),
            {
                "id": str(uuid.uuid4()),
                "provider_id": provider_id,
                **entry,
                "free_tier_eligible": entry["free_tier_eligible"],
                "availability": True,
                "metadata_json": entry["metadata_json"],
            },
        )


def downgrade() -> None:
    conn = op.get_bind()
    provider = conn.execute(
        sa.text("SELECT id FROM cloud_providers WHERE provider_name = 'google_cloud'")
    ).first()
    if provider is None:
        return

    provider_id = provider[0]
    for entry in _CPU_ENTRIES:
        conn.execute(
            sa.text(
                """
                DELETE FROM gpu_catalog
                WHERE provider_id = :provider_id
                  AND instance_type = :instance_type
                  AND region = :region
                """
            ),
            {
                "provider_id": provider_id,
                "instance_type": entry["instance_type"],
                "region": entry["region"],
            },
        )
