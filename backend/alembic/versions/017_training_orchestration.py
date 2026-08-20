"""Training orchestration — checkpoints and retry metadata.

Revision ID: 017_training_orchestration
Revises: 016_gpu_lifecycle_ops
"""

from alembic import op
import sqlalchemy as sa

revision = "017_training_orchestration"
down_revision = "016_gpu_lifecycle_ops"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("training_jobs", sa.Column("failure_reason", sa.Text(), nullable=True))
    op.add_column(
        "training_jobs",
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("training_jobs", sa.Column("last_error", sa.Text(), nullable=True))
    op.add_column(
        "training_jobs",
        sa.Column("gpu_utilization_pct", sa.Float(), nullable=True),
    )
    op.add_column(
        "training_jobs",
        sa.Column("memory_used_mb", sa.Float(), nullable=True),
    )

    op.create_table(
        "training_checkpoints",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("training_job_id", sa.String(length=36), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("step", sa.Integer(), nullable=False, default=0),
        sa.Column("epoch", sa.Integer(), nullable=True),
        sa.Column("loss", sa.Float(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["training_job_id"], ["training_jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_training_checkpoints_training_job_id",
        "training_checkpoints",
        ["training_job_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_training_checkpoints_training_job_id", table_name="training_checkpoints")
    op.drop_table("training_checkpoints")
    op.drop_column("training_jobs", "memory_used_mb")
    op.drop_column("training_jobs", "gpu_utilization_pct")
    op.drop_column("training_jobs", "last_error")
    op.drop_column("training_jobs", "retry_count")
    op.drop_column("training_jobs", "failure_reason")
