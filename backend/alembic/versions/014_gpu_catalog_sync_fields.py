"""GPU catalog sync metadata — external SKU id and last synced timestamp.

Revision ID: 014_gpu_catalog_sync
Revises: 013_translation_history
"""

from alembic import op
import sqlalchemy as sa

revision = "014_gpu_catalog_sync"
down_revision = "013_translation_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "gpu_catalog",
        sa.Column("external_sku_id", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "gpu_catalog",
        sa.Column(
            "last_synced_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_gpu_catalog_external_sku_id",
        "gpu_catalog",
        ["external_sku_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_gpu_catalog_external_sku_id", table_name="gpu_catalog")
    op.drop_column("gpu_catalog", "last_synced_at")
    op.drop_column("gpu_catalog", "external_sku_id")
