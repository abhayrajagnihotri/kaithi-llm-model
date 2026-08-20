"""GPU catalog compute category + Free Tier eligibility.

Revision ID: 020_gpu_compute_category
Revises: 019_google_cloud_provider
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "020_gpu_compute_category"
down_revision = "019_google_cloud_provider"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "gpu_catalog",
        sa.Column(
            "category",
            sa.String(length=32),
            nullable=False,
            server_default="GPU_PAID",
        ),
    )
    op.add_column(
        "gpu_catalog",
        sa.Column(
            "free_tier_eligible",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.create_index("ix_gpu_catalog_category", "gpu_catalog", ["category"])


def downgrade() -> None:
    op.drop_index("ix_gpu_catalog_category", table_name="gpu_catalog")
    op.drop_column("gpu_catalog", "free_tier_eligible")
    op.drop_column("gpu_catalog", "category")
