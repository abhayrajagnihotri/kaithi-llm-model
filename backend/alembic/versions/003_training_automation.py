"""Training automation schema — expanded TrainingJob + model registry.

Revision ID: 003_training_automation
Revises: 002_production
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "003_training_automation"
down_revision = "002_production"
branch_labels = None
depends_on = None

NEW_STATUSES = (
    "CREATED",
    "DATASET_PREPARATION",
    "TRAINING_RUNNING",
    "EVALUATION",
    "COMPLETED",
    "FAILED",
)

REGISTRY_STATUS_VALUES = ("PRODUCTION", "STAGING", "ARCHIVED")


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE training_jobs ALTER COLUMN status DROP DEFAULT")
        op.execute("ALTER TYPE training_job_status_enum RENAME TO training_job_status_enum_old")
        new_status = postgresql.ENUM(*NEW_STATUSES, name="training_job_status_enum")
        new_status.create(bind, checkfirst=True)
        op.execute(
            """
            ALTER TABLE training_jobs
            ALTER COLUMN status TYPE training_job_status_enum
            USING (
                CASE status::text
                    WHEN 'PENDING' THEN 'CREATED'
                    WHEN 'RUNNING' THEN 'TRAINING_RUNNING'
                    WHEN 'COMPLETED' THEN 'COMPLETED'
                    WHEN 'FAILED' THEN 'FAILED'
                    ELSE 'CREATED'
                END
            )::training_job_status_enum
            """
        )
        op.execute("ALTER TABLE training_jobs ALTER COLUMN status SET DEFAULT 'CREATED'")
        op.execute("DROP TYPE training_job_status_enum_old")

    op.add_column("training_jobs", sa.Column("job_id", sa.String(length=64), nullable=True))
    op.add_column("training_jobs", sa.Column("dataset_version", sa.String(length=64), nullable=True))
    op.add_column("training_jobs", sa.Column("training_logs", sa.Text(), nullable=True))
    op.add_column("training_jobs", sa.Column("accuracy_score", sa.Float(), nullable=True))
    op.add_column("training_jobs", sa.Column("progress", sa.Float(), nullable=False, server_default="0"))
    op.add_column("training_jobs", sa.Column("error_message", sa.Text(), nullable=True))
    op.add_column("training_jobs", sa.Column("dataset_snapshot_path", sa.Text(), nullable=True))
    op.add_column("training_jobs", sa.Column("dataset_ids_json", sa.Text(), nullable=True))
    op.add_column("training_jobs", sa.Column("output_model_path", sa.Text(), nullable=True))
    op.add_column("training_jobs", sa.Column("evaluation_report_path", sa.Text(), nullable=True))

    op.execute(
        """
        UPDATE training_jobs
        SET job_id = 'training_job_' || substr(id, 1, 8),
            dataset_version = 'legacy-v1'
        WHERE job_id IS NULL
        """
    )
    op.alter_column("training_jobs", "job_id", nullable=False)
    op.alter_column("training_jobs", "dataset_version", nullable=False)
    op.create_index("ix_training_jobs_job_id", "training_jobs", ["job_id"], unique=True)

    registry_status = postgresql.ENUM(*REGISTRY_STATUS_VALUES, name="model_registry_status_enum")
    registry_status.create(bind, checkfirst=True)
    registry_status_col = postgresql.ENUM(
        *REGISTRY_STATUS_VALUES,
        name="model_registry_status_enum",
        create_type=False,
    )
    op.create_table(
        "model_registry",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("model_name", sa.String(length=128), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("accuracy", sa.Float(), nullable=False),
        sa.Column("training_job_id", sa.String(length=36), nullable=True),
        sa.Column("evaluation_report_path", sa.Text(), nullable=True),
        sa.Column("status", registry_status_col, nullable=False, server_default="STAGING"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_model_registry_model_name", "model_registry", ["model_name"])
    op.create_index("ix_model_registry_status", "model_registry", ["status"])


def downgrade() -> None:
    op.drop_index("ix_model_registry_status", table_name="model_registry")
    op.drop_index("ix_model_registry_model_name", table_name="model_registry")
    op.drop_table("model_registry")
    postgresql.ENUM(name="model_registry_status_enum").drop(op.get_bind(), checkfirst=True)

    op.drop_index("ix_training_jobs_job_id", table_name="training_jobs")
    op.drop_column("training_jobs", "evaluation_report_path")
    op.drop_column("training_jobs", "output_model_path")
    op.drop_column("training_jobs", "dataset_ids_json")
    op.drop_column("training_jobs", "dataset_snapshot_path")
    op.drop_column("training_jobs", "error_message")
    op.drop_column("training_jobs", "progress")
    op.drop_column("training_jobs", "accuracy_score")
    op.drop_column("training_jobs", "training_logs")
    op.drop_column("training_jobs", "dataset_version")
    op.drop_column("training_jobs", "job_id")
