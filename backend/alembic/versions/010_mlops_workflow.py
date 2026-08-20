"""MLOps workflow — GPU config, base models, audit logs, registry extensions.

Revision ID: 010_mlops_workflow
Revises: 009_inference_logs
"""

from alembic import op
import sqlalchemy as sa

revision = "010_mlops_workflow"
down_revision = "009_inference_logs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    # GPU configurations
    op.create_table(
        "gpu_configurations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("host", sa.String(length=256), nullable=False),
        sa.Column("port", sa.Integer(), nullable=False),
        sa.Column("ssh_username", sa.String(length=128), nullable=True),
        sa.Column("ssh_password_encrypted", sa.Text(), nullable=True),
        sa.Column("ssh_private_key_encrypted", sa.Text(), nullable=True),
        sa.Column("api_token_encrypted", sa.Text(), nullable=True),
        sa.Column("gpu_type", sa.String(length=128), nullable=True),
        sa.Column("cuda_version", sa.String(length=32), nullable=True),
        sa.Column("driver_version", sa.String(length=64), nullable=True),
        sa.Column("memory_capacity_gb", sa.Float(), nullable=True),
        sa.Column("available_vram_gb", sa.Float(), nullable=True),
        sa.Column("gpu_utilization_pct", sa.Float(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "connection_status",
            sa.Enum(
                "UNKNOWN",
                "CONNECTED",
                "DISCONNECTED",
                "ERROR",
                name="gpu_connection_status_enum",
                native_enum=True,
            ),
            nullable=False,
            server_default="UNKNOWN",
        ),
        sa.Column("last_validated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    # Base models (HuggingFace downloads)
    op.create_table(
        "base_models",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("huggingface_id", sa.String(length=256), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("local_path", sa.Text(), nullable=True),
        sa.Column("storage_key", sa.Text(), nullable=True),
        sa.Column("size_gb", sa.Float(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING",
                "DOWNLOADING",
                "VERIFYING",
                "READY",
                "FAILED",
                name="base_model_status_enum",
                native_enum=True,
            ),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("download_progress", sa.Float(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_base_models_name", "base_models", ["name"])
    op.create_index("ix_base_models_status", "base_models", ["status"])

    # Admin audit logs
    op.create_table(
        "admin_audit_logs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("admin_user_id", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=128), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=False),
        sa.Column("resource_id", sa.String(length=64), nullable=True),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_admin_audit_logs_admin_user_id", "admin_audit_logs", ["admin_user_id"])
    op.create_index("ix_admin_audit_logs_action", "admin_audit_logs", ["action"])
    op.create_index("ix_admin_audit_logs_created_at", "admin_audit_logs", ["created_at"])

    # Model registry extensions
    op.add_column("model_registry", sa.Column("base_model", sa.String(length=256), nullable=True))
    op.add_column(
        "model_registry", sa.Column("training_status", sa.String(length=64), nullable=True)
    )
    op.add_column("model_registry", sa.Column("checkpoint_path", sa.Text(), nullable=True))
    op.add_column("model_registry", sa.Column("gpu_used", sa.String(length=128), nullable=True))
    op.add_column("model_registry", sa.Column("training_logs", sa.Text(), nullable=True))
    op.add_column(
        "model_registry", sa.Column("deployment_status", sa.String(length=64), nullable=True)
    )

    # Training job extensions
    op.add_column(
        "training_jobs", sa.Column("gpu_config_id", sa.String(length=36), nullable=True)
    )
    op.add_column(
        "training_jobs",
        sa.Column("current_epoch", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("training_jobs", sa.Column("current_loss", sa.Float(), nullable=True))
    op.add_column(
        "training_jobs",
        sa.Column("estimated_completion_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "training_jobs", sa.Column("paused_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_index("ix_training_jobs_gpu_config_id", "training_jobs", ["gpu_config_id"])

    if bind.dialect.name == "postgresql":
        op.execute(
            "ALTER TYPE training_job_status_enum ADD VALUE IF NOT EXISTS 'PAUSED'"
        )


def downgrade() -> None:
    op.drop_index("ix_training_jobs_gpu_config_id", table_name="training_jobs")
    op.drop_column("training_jobs", "paused_at")
    op.drop_column("training_jobs", "estimated_completion_at")
    op.drop_column("training_jobs", "current_loss")
    op.drop_column("training_jobs", "current_epoch")
    op.drop_column("training_jobs", "gpu_config_id")

    op.drop_column("model_registry", "deployment_status")
    op.drop_column("model_registry", "training_logs")
    op.drop_column("model_registry", "gpu_used")
    op.drop_column("model_registry", "checkpoint_path")
    op.drop_column("model_registry", "training_status")
    op.drop_column("model_registry", "base_model")

    op.drop_index("ix_admin_audit_logs_created_at", table_name="admin_audit_logs")
    op.drop_index("ix_admin_audit_logs_action", table_name="admin_audit_logs")
    op.drop_index("ix_admin_audit_logs_admin_user_id", table_name="admin_audit_logs")
    op.drop_table("admin_audit_logs")

    op.drop_index("ix_base_models_status", table_name="base_models")
    op.drop_index("ix_base_models_name", table_name="base_models")
    op.drop_table("base_models")

    op.drop_table("gpu_configurations")
