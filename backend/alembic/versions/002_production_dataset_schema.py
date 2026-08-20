"""Production dataset schema — file_path, file_size, storage_provider, TrainingJob fields.

Revision ID: 002_production
Revises: 001_initial
"""

from alembic import op
import sqlalchemy as sa

revision = "002_production"
down_revision = "001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("datasets", "storage_key", new_column_name="file_path")

    op.add_column("datasets", sa.Column("file_size", sa.BigInteger(), nullable=False, server_default="0"))
    op.add_column(
        "datasets",
        sa.Column("storage_provider", sa.String(length=32), nullable=False, server_default="local"),
    )

    op.add_column("training_jobs", sa.Column("model_version", sa.String(length=64), nullable=False, server_default="1.0.0"))
    op.add_column("training_jobs", sa.Column("started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("training_jobs", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))

    op.drop_column("training_jobs", "threshold")
    op.drop_column("training_jobs", "notes")
    op.drop_column("training_jobs", "created_at")


def downgrade() -> None:
    op.add_column(
        "training_jobs",
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.add_column("training_jobs", sa.Column("notes", sa.Text(), nullable=True))
    op.add_column("training_jobs", sa.Column("threshold", sa.Integer(), nullable=False, server_default="50000"))

    op.drop_column("training_jobs", "completed_at")
    op.drop_column("training_jobs", "started_at")
    op.drop_column("training_jobs", "model_version")

    op.drop_column("datasets", "storage_provider")
    op.drop_column("datasets", "file_size")

    op.alter_column("datasets", "file_path", new_column_name="storage_key")
