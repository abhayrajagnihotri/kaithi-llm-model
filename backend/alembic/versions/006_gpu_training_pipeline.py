"""GPU training pipeline fields and LOADING_MODEL status.

Adds training_config_json, current_step, total_steps to training_jobs and
LOADING_MODEL to the training job status enum. All columns are nullable or
carry defaults so existing rows are preserved.

Revision ID: 006_gpu_training
Revises: 005_dataset_versions
"""

from alembic import op
import sqlalchemy as sa

revision = "006_gpu_training"
down_revision = "005_dataset_versions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    op.add_column("training_jobs", sa.Column("training_config_json", sa.Text(), nullable=True))
    op.add_column(
        "training_jobs",
        sa.Column("current_step", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("training_jobs", sa.Column("total_steps", sa.Integer(), nullable=True))

    if bind.dialect.name == "postgresql":
        op.execute(
            "ALTER TYPE training_job_status_enum ADD VALUE IF NOT EXISTS 'LOADING_MODEL'"
        )


def downgrade() -> None:
    op.drop_column("training_jobs", "total_steps")
    op.drop_column("training_jobs", "current_step")
    op.drop_column("training_jobs", "training_config_json")
    # LOADING_MODEL enum value left in place on downgrade.
