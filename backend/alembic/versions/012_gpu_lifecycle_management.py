"""GPU lifecycle management — standalone GPU pool, lifecycle states, usage metrics.

Revision ID: 012_gpu_lifecycle
Revises: 011_multi_cloud_gpu
"""

from alembic import op
import sqlalchemy as sa

revision = "012_gpu_lifecycle"
down_revision = "011_multi_cloud_gpu"
branch_labels = None
depends_on = None


_NEW_INSTANCE_STATUSES = ("PROVISIONING", "BOOTING", "RUNNING", "STOPPED")


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # 1) Extend the GPU instance status enum with lifecycle states.
    if is_postgres:
        for value in _NEW_INSTANCE_STATUSES:
            op.execute(
                f"ALTER TYPE gpu_instance_status_enum ADD VALUE IF NOT EXISTS '{value}'"
            )

    # 2) GPU purpose enum (Training vs Inference).
    gpu_purpose = sa.Enum("TRAINING", "INFERENCE", name="gpu_purpose_enum", native_enum=True)
    gpu_purpose.create(bind, checkfirst=True)

    # 3) Standalone-pool columns on gpu_instances.
    op.add_column("gpu_instances", sa.Column("name", sa.String(length=128), nullable=True))
    op.add_column(
        "gpu_instances",
        sa.Column("purpose", gpu_purpose, nullable=False, server_default="TRAINING"),
    )
    op.add_column("gpu_instances", sa.Column("created_by", sa.String(length=64), nullable=True))
    op.add_column(
        "gpu_instances",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    # 4) Time-series GPU metrics.
    op.create_table(
        "gpu_usage_logs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("gpu_instance_id", sa.String(length=36), nullable=False),
        sa.Column("metrics_json", sa.Text(), nullable=True),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["gpu_instance_id"], ["gpu_instances.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_gpu_usage_logs_gpu_instance_id", "gpu_usage_logs", ["gpu_instance_id"]
    )
    op.create_index("ix_gpu_usage_logs_recorded_at", "gpu_usage_logs", ["recorded_at"])


def downgrade() -> None:
    bind = op.get_bind()

    op.drop_index("ix_gpu_usage_logs_recorded_at", table_name="gpu_usage_logs")
    op.drop_index("ix_gpu_usage_logs_gpu_instance_id", table_name="gpu_usage_logs")
    op.drop_table("gpu_usage_logs")

    op.drop_column("gpu_instances", "updated_at")
    op.drop_column("gpu_instances", "created_by")
    op.drop_column("gpu_instances", "purpose")
    op.drop_column("gpu_instances", "name")

    sa.Enum(name="gpu_purpose_enum").drop(bind, checkfirst=True)
    # Postgres cannot DROP individual enum values; the added instance-status values remain.
