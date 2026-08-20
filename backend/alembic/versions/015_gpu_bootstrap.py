"""GPU bootstrap tracking columns on gpu_instances.

Revision ID: 015_gpu_bootstrap
Revises: 014_gpu_catalog_sync
"""

from alembic import op
import sqlalchemy as sa

revision = "015_gpu_bootstrap"
down_revision = "014_gpu_catalog_sync"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    bootstrap_status = sa.Enum(
        "CREATED",
        "BOOTSTRAPPING",
        "INSTALLING_DRIVER",
        "INSTALLING_DOCKER",
        "VERIFYING_GPU",
        "READY",
        "FAILED",
        name="gpu_bootstrap_status_enum",
        native_enum=True,
    )
    if is_postgres:
        bootstrap_status.create(bind, checkfirst=True)

    op.add_column(
        "gpu_instances",
        sa.Column("bootstrap_status", bootstrap_status, nullable=True),
    )
    op.add_column(
        "gpu_instances",
        sa.Column("bootstrap_step", sa.String(length=256), nullable=True),
    )
    op.add_column(
        "gpu_instances",
        sa.Column("bootstrap_logs", sa.Text(), nullable=True),
    )
    op.add_column(
        "gpu_instances",
        sa.Column("last_health_check", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "gpu_instances",
        sa.Column("gpu_ready_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "gpu_instances",
        sa.Column("failure_reason", sa.Text(), nullable=True),
    )
    op.create_index(
        "ix_gpu_instances_bootstrap_status",
        "gpu_instances",
        ["bootstrap_status"],
    )


def downgrade() -> None:
    op.drop_index("ix_gpu_instances_bootstrap_status", table_name="gpu_instances")
    op.drop_column("gpu_instances", "failure_reason")
    op.drop_column("gpu_instances", "gpu_ready_at")
    op.drop_column("gpu_instances", "last_health_check")
    op.drop_column("gpu_instances", "bootstrap_logs")
    op.drop_column("gpu_instances", "bootstrap_step")
    op.drop_column("gpu_instances", "bootstrap_status")

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        sa.Enum(name="gpu_bootstrap_status_enum").drop(bind, checkfirst=True)
