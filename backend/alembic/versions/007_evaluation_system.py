"""Evaluation job system and extended model registry statuses.

Revision ID: 007_evaluation
Revises: 006_gpu_training
"""

from alembic import op
import sqlalchemy as sa

revision = "007_evaluation"
down_revision = "006_gpu_training"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    if bind.dialect.name == "postgresql":
        for value in (
            "TRAINED",
            "EVALUATION_RUNNING",
            "EVALUATION_COMPLETED",
            "APPROVED",
            "NEEDS_REVIEW",
        ):
            op.execute(
                f"ALTER TYPE model_registry_status_enum ADD VALUE IF NOT EXISTS '{value}'"
            )

    op.create_table(
        "evaluation_jobs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("evaluation_id", sa.String(length=64), nullable=False),
        sa.Column("model_id", sa.String(length=36), nullable=False),
        sa.Column("model_version", sa.String(length=128), nullable=False),
        sa.Column("evaluation_dataset", sa.String(length=64), nullable=False),
        sa.Column("dataset_version_id", sa.String(length=36), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "queued",
                "running",
                "completed",
                "failed",
                name="evaluation_job_status_enum",
            ),
            nullable=False,
            server_default="queued",
        ),
        sa.Column("progress", sa.Float(), nullable=False, server_default="0"),
        sa.Column("metrics_json", sa.Text(), nullable=True),
        sa.Column("report_path", sa.Text(), nullable=True),
        sa.Column(
            "report_status",
            sa.Enum(
                "passed",
                "needs_review",
                name="evaluation_report_status_enum",
            ),
            nullable=True,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("evaluation_id"),
    )
    op.create_index("ix_evaluation_jobs_model_id", "evaluation_jobs", ["model_id"])
    op.create_index("ix_evaluation_jobs_status", "evaluation_jobs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_evaluation_jobs_status", table_name="evaluation_jobs")
    op.drop_index("ix_evaluation_jobs_model_id", table_name="evaluation_jobs")
    op.drop_table("evaluation_jobs")
