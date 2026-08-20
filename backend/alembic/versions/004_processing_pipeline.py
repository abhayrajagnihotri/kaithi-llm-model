"""Dataset processing pipeline tracking fields.

Adds processing_status, validation_status, quality_score, processed_file_path,
and processed_at to the datasets table. All columns are nullable or carry a
server default so existing rows are preserved.

Revision ID: 004_processing_pipeline
Revises: 003_training_automation
"""

from alembic import op
import sqlalchemy as sa

revision = "004_processing_pipeline"
down_revision = "003_training_automation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "datasets",
        sa.Column(
            "processing_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending",
        ),
    )
    op.add_column("datasets", sa.Column("validation_status", sa.String(length=32), nullable=True))
    op.add_column("datasets", sa.Column("quality_score", sa.Float(), nullable=True))
    op.add_column("datasets", sa.Column("processed_file_path", sa.Text(), nullable=True))
    op.add_column("datasets", sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True))

    op.create_index("ix_datasets_processing_status", "datasets", ["processing_status"])

    # Backfill processing_status for existing rows based on their dataset status.
    op.execute(
        """
        UPDATE datasets
        SET processing_status = CASE status::text
            WHEN 'UPLOADED' THEN 'pending'
            WHEN 'PROCESSING' THEN 'processing'
            WHEN 'READY_FOR_TRAINING' THEN 'completed'
            WHEN 'USED_FOR_TRAINING' THEN 'completed'
            WHEN 'FAILED' THEN 'failed'
            ELSE 'pending'
        END
        """
    )
    # Mirror legacy validation_score (0-1) into quality_score (0-100) where present.
    op.execute(
        """
        UPDATE datasets
        SET quality_score = ROUND((validation_score * 100)::numeric, 2),
            validation_status = CASE
                WHEN validation_score >= 0.7 THEN 'valid'
                ELSE 'invalid'
            END
        WHERE validation_score IS NOT NULL
        """
    )


def downgrade() -> None:
    op.drop_index("ix_datasets_processing_status", table_name="datasets")
    op.drop_column("datasets", "processed_at")
    op.drop_column("datasets", "processed_file_path")
    op.drop_column("datasets", "quality_score")
    op.drop_column("datasets", "validation_status")
    op.drop_column("datasets", "processing_status")
