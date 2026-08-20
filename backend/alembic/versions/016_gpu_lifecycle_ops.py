"""GPU lifecycle operations — sync, health, retry, cleanup metadata.

Revision ID: 016_gpu_lifecycle_ops
Revises: 015_gpu_bootstrap
"""

from alembic import op
import sqlalchemy as sa

revision = "016_gpu_lifecycle_ops"
down_revision = "015_gpu_bootstrap"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    health_status = sa.Enum(
        "HEALTHY",
        "WARNING",
        "FAILED",
        "UNKNOWN",
        name="gpu_health_status_enum",
        native_enum=True,
    )
    if is_postgres:
        health_status.create(bind, checkfirst=True)

    op.add_column(
        "gpu_instances",
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "gpu_instances",
        sa.Column("provider_status_raw", sa.Text(), nullable=True),
    )
    op.add_column(
        "gpu_instances",
        sa.Column("health_status", health_status, nullable=True),
    )
    op.add_column(
        "gpu_instances",
        sa.Column("destroy_reason", sa.Text(), nullable=True),
    )
    op.add_column(
        "gpu_instances",
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "gpu_instances",
        sa.Column("last_error", sa.Text(), nullable=True),
    )
    op.add_column(
        "gpu_instances",
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "gpu_instances",
        sa.Column("last_idle_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_gpu_instances_health_status",
        "gpu_instances",
        ["health_status"],
    )
    op.create_index(
        "ix_gpu_instances_last_synced_at",
        "gpu_instances",
        ["last_synced_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_gpu_instances_last_synced_at", table_name="gpu_instances")
    op.drop_index("ix_gpu_instances_health_status", table_name="gpu_instances")
    op.drop_column("gpu_instances", "last_idle_at")
    op.drop_column("gpu_instances", "next_retry_at")
    op.drop_column("gpu_instances", "last_error")
    op.drop_column("gpu_instances", "retry_count")
    op.drop_column("gpu_instances", "destroy_reason")
    op.drop_column("gpu_instances", "health_status")
    op.drop_column("gpu_instances", "provider_status_raw")
    op.drop_column("gpu_instances", "last_synced_at")

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        sa.Enum(name="gpu_health_status_enum").drop(bind, checkfirst=True)
