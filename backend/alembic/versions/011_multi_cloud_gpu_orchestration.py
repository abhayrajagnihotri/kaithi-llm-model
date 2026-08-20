"""Multi-cloud GPU orchestration — cloud providers, GPU catalog, instances.

Revision ID: 011_multi_cloud_gpu
Revises: 010_mlops_workflow
"""

from alembic import op
import sqlalchemy as sa

revision = "011_multi_cloud_gpu"
down_revision = "010_mlops_workflow"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cloud_providers",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider_name", sa.String(length=64), nullable=False),
        sa.Column("encrypted_credentials", sa.Text(), nullable=True),
        sa.Column("configuration", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum("ACTIVE", "INACTIVE", "ERROR", name="cloud_provider_status_enum", native_enum=True),
            nullable=False,
            server_default="INACTIVE",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_name"),
    )
    op.create_index("ix_cloud_providers_provider_name", "cloud_providers", ["provider_name"])

    op.create_table(
        "gpu_catalog",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider_id", sa.String(length=36), nullable=False),
        sa.Column("gpu_name", sa.String(length=128), nullable=False),
        sa.Column("instance_type", sa.String(length=128), nullable=False),
        sa.Column("vram_gb", sa.Float(), nullable=False),
        sa.Column("cpu_cores", sa.Integer(), nullable=False, server_default="4"),
        sa.Column("ram_gb", sa.Float(), nullable=False, server_default="16"),
        sa.Column("region", sa.String(length=64), nullable=False),
        sa.Column("hourly_cost", sa.Float(), nullable=False),
        sa.Column("availability", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("metadata_json", sa.String(length=2048), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["provider_id"], ["cloud_providers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_gpu_catalog_provider_id", "gpu_catalog", ["provider_id"])

    op.create_table(
        "gpu_instances",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("provider_id", sa.String(length=36), nullable=True),
        sa.Column("catalog_id", sa.String(length=36), nullable=True),
        sa.Column("instance_id", sa.String(length=128), nullable=False),
        sa.Column("gpu_type", sa.String(length=128), nullable=False),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("region", sa.String(length=64), nullable=True),
        sa.Column("hourly_cost", sa.Float(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "CREATING",
                "READY",
                "TRAINING",
                "COMPLETED",
                "FAILED",
                "TERMINATED",
                name="gpu_instance_status_enum",
                native_enum=True,
            ),
            nullable=False,
            server_default="CREATING",
        ),
        sa.Column("gpu_details_json", sa.Text(), nullable=True),
        sa.Column("training_job_id", sa.String(length=36), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("terminated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["provider_id"], ["cloud_providers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["catalog_id"], ["gpu_catalog.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_gpu_instances_provider", "gpu_instances", ["provider"])
    op.create_index("ix_gpu_instances_instance_id", "gpu_instances", ["instance_id"])
    op.create_index("ix_gpu_instances_status", "gpu_instances", ["status"])
    op.create_index("ix_gpu_instances_training_job_id", "gpu_instances", ["training_job_id"])

    # Extend training_jobs for multi-cloud orchestration
    op.add_column("training_jobs", sa.Column("cloud_provider_id", sa.String(length=36), nullable=True))
    op.add_column("training_jobs", sa.Column("gpu_catalog_id", sa.String(length=36), nullable=True))
    op.add_column("training_jobs", sa.Column("gpu_instance_id", sa.String(length=36), nullable=True))
    op.add_column("training_jobs", sa.Column("provider", sa.String(length=64), nullable=True))
    op.add_column("training_jobs", sa.Column("gpu_type", sa.String(length=128), nullable=True))
    op.add_column("training_jobs", sa.Column("estimated_cost_usd", sa.Float(), nullable=True))
    op.add_column("training_jobs", sa.Column("total_epochs", sa.Integer(), nullable=True))
    op.create_index("ix_training_jobs_cloud_provider_id", "training_jobs", ["cloud_provider_id"])
    op.create_index("ix_training_jobs_gpu_catalog_id", "training_jobs", ["gpu_catalog_id"])
    op.create_index("ix_training_jobs_gpu_instance_id", "training_jobs", ["gpu_instance_id"])

    # Add new training job status enum values
    for value in (
        "PROVISIONING_GPU",
        "CONFIGURING_ENVIRONMENT",
        "STARTING_TRAINING",
        "UPLOADING_MODEL",
        "CLEANING_RESOURCE",
    ):
        op.execute(f"ALTER TYPE training_job_status_enum ADD VALUE IF NOT EXISTS '{value}'")


def downgrade() -> None:
    op.drop_index("ix_training_jobs_gpu_instance_id", table_name="training_jobs")
    op.drop_index("ix_training_jobs_gpu_catalog_id", table_name="training_jobs")
    op.drop_index("ix_training_jobs_cloud_provider_id", table_name="training_jobs")
    op.drop_column("training_jobs", "total_epochs")
    op.drop_column("training_jobs", "estimated_cost_usd")
    op.drop_column("training_jobs", "gpu_type")
    op.drop_column("training_jobs", "provider")
    op.drop_column("training_jobs", "gpu_instance_id")
    op.drop_column("training_jobs", "gpu_catalog_id")
    op.drop_column("training_jobs", "cloud_provider_id")

    op.drop_index("ix_gpu_instances_training_job_id", table_name="gpu_instances")
    op.drop_index("ix_gpu_instances_status", table_name="gpu_instances")
    op.drop_index("ix_gpu_instances_instance_id", table_name="gpu_instances")
    op.drop_index("ix_gpu_instances_provider", table_name="gpu_instances")
    op.drop_table("gpu_instances")

    op.drop_index("ix_gpu_catalog_provider_id", table_name="gpu_catalog")
    op.drop_table("gpu_catalog")

    op.drop_index("ix_cloud_providers_provider_name", table_name="cloud_providers")
    op.drop_table("cloud_providers")

    op.execute("DROP TYPE IF EXISTS gpu_instance_status_enum")
    op.execute("DROP TYPE IF EXISTS cloud_provider_status_enum")
