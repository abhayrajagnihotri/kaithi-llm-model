"""Initial dataset tables

Revision ID: 001_initial
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "001_initial"
down_revision = None
branch_labels = None
depends_on = None

DATASET_STATUS_VALUES = (
    "UPLOADED",
    "PROCESSING",
    "READY_FOR_TRAINING",
    "FAILED",
    "USED_FOR_TRAINING",
)

JOB_STATUS_VALUES = (
    "PENDING",
    "RUNNING",
    "COMPLETED",
    "FAILED",
)


def upgrade() -> None:
    bind = op.get_bind()

    dataset_status = postgresql.ENUM(*DATASET_STATUS_VALUES, name="dataset_status_enum")
    job_status = postgresql.ENUM(*JOB_STATUS_VALUES, name="training_job_status_enum")
    dataset_status.create(bind, checkfirst=True)
    job_status.create(bind, checkfirst=True)

    dataset_status_col = postgresql.ENUM(
        *DATASET_STATUS_VALUES,
        name="dataset_status_enum",
        create_type=False,
    )
    job_status_col = postgresql.ENUM(
        *JOB_STATUS_VALUES,
        name="training_job_status_enum",
        create_type=False,
    )

    op.create_table(
        "datasets",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("file_name", sa.String(length=512), nullable=False),
        sa.Column("file_url", sa.Text(), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("file_type", sa.String(length=128), nullable=False),
        sa.Column("language", sa.String(length=32), nullable=False, server_default="kaithi"),
        sa.Column("status", dataset_status_col, nullable=False, server_default="UPLOADED"),
        sa.Column("validation_score", sa.Float(), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_datasets_user_id", "datasets", ["user_id"])
    op.create_index("ix_datasets_status", "datasets", ["status"])
    op.create_index("ix_datasets_content_hash", "datasets", ["content_hash"])

    op.create_table(
        "training_jobs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("status", job_status_col, nullable=False, server_default="PENDING"),
        sa.Column("dataset_count", sa.Integer(), nullable=False),
        sa.Column("threshold", sa.Integer(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    bind = op.get_bind()

    op.drop_table("training_jobs")
    op.drop_index("ix_datasets_content_hash", table_name="datasets")
    op.drop_index("ix_datasets_status", table_name="datasets")
    op.drop_index("ix_datasets_user_id", table_name="datasets")
    op.drop_table("datasets")

    postgresql.ENUM(name="training_job_status_enum").drop(bind, checkfirst=True)
    postgresql.ENUM(name="dataset_status_enum").drop(bind, checkfirst=True)
