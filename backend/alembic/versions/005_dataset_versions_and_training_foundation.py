"""Dataset versions + training job management foundation.

Adds the dataset_versions table (versioned, training-ready dataset snapshots)
and extends training_jobs with foundation fields for explicit, admin-created
jobs. Also adds CANCELLED to the training job status enum. All training_jobs
columns are nullable or carry a server default so existing rows are preserved.

Revision ID: 005_dataset_versions
Revises: 004_processing_pipeline
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "005_dataset_versions"
down_revision = "004_processing_pipeline"
branch_labels = None
depends_on = None


dataset_version_status = postgresql.ENUM(
    "DRAFT",
    "READY",
    "ARCHIVED",
    name="dataset_version_status_enum",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()

    if bind.dialect.name == "postgresql":
        op.execute(
            """
            DO $$ BEGIN
                CREATE TYPE dataset_version_status_enum AS ENUM ('DRAFT', 'READY', 'ARCHIVED');
            EXCEPTION
                WHEN duplicate_object THEN NULL;
            END $$;
            """
        )

    # --- dataset_versions table ---------------------------------------------
    op.create_table(
        "dataset_versions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=256), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            dataset_version_status,
            nullable=False,
            server_default="DRAFT",
        ),
        sa.Column("source_upload_ids_json", sa.Text(), nullable=True),
        sa.Column("total_records", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("valid_records", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rejected_records", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicate_records", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("quality_score", sa.Float(), nullable=True),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("train_path", sa.Text(), nullable=True),
        sa.Column("validation_path", sa.Text(), nullable=True),
        sa.Column("test_path", sa.Text(), nullable=True),
        sa.Column("train_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("validation_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("test_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_dataset_versions_version", "dataset_versions", ["version"], unique=True)
    op.create_index("ix_dataset_versions_status", "dataset_versions", ["status"])

    # --- training_jobs foundation columns -----------------------------------
    op.add_column(
        "training_jobs",
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.add_column("training_jobs", sa.Column("model_name", sa.String(length=128), nullable=True))
    op.add_column(
        "training_jobs",
        sa.Column("training_type", sa.String(length=32), nullable=False, server_default="fine_tune"),
    )
    op.add_column("training_jobs", sa.Column("checkpoint_path", sa.Text(), nullable=True))
    op.add_column("training_jobs", sa.Column("created_by", sa.String(length=64), nullable=True))
    op.add_column("training_jobs", sa.Column("dataset_version_id", sa.String(length=36), nullable=True))
    op.create_index(
        "ix_training_jobs_dataset_version_id", "training_jobs", ["dataset_version_id"]
    )

    # --- add CANCELLED to training_job_status_enum (Postgres only) -----------
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TYPE training_job_status_enum ADD VALUE IF NOT EXISTS 'CANCELLED'")


def downgrade() -> None:
    bind = op.get_bind()

    op.drop_index("ix_training_jobs_dataset_version_id", table_name="training_jobs")
    op.drop_column("training_jobs", "dataset_version_id")
    op.drop_column("training_jobs", "created_by")
    op.drop_column("training_jobs", "checkpoint_path")
    op.drop_column("training_jobs", "training_type")
    op.drop_column("training_jobs", "model_name")
    op.drop_column("training_jobs", "created_at")

    op.drop_index("ix_dataset_versions_status", table_name="dataset_versions")
    op.drop_index("ix_dataset_versions_version", table_name="dataset_versions")
    op.drop_table("dataset_versions")
    dataset_version_status.drop(bind, checkfirst=True)
    # Note: removing a value from a Postgres enum is non-trivial; CANCELLED is
    # left in place on downgrade.
