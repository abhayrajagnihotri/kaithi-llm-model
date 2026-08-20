"""Upload scoring — upload_status and per-upload score fields.

Revision ID: 018_upload_scoring
Revises: 017_training_orchestration
"""

from alembic import op
import sqlalchemy as sa

revision = "018_upload_scoring"
down_revision = "017_training_orchestration"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "datasets",
        sa.Column("upload_status", sa.String(length=32), nullable=False, server_default="PENDING"),
    )
    op.add_column("datasets", sa.Column("score", sa.Float(), nullable=True))
    op.create_index("ix_datasets_upload_status", "datasets", ["upload_status"])

    # Backfill from existing pipeline state.
    op.execute(
        """
        UPDATE datasets
        SET upload_status = 'SUCCESS',
            score = COALESCE(quality_score, ROUND((validation_score * 100)::numeric, 2))
        WHERE status IN ('READY_FOR_TRAINING', 'USED_FOR_TRAINING')
        """
    )
    op.execute(
        """
        UPDATE datasets
        SET upload_status = 'FAILED',
            score = 0,
            quality_score = COALESCE(quality_score, 0),
            validation_score = 0
        WHERE status = 'FAILED'
        """
    )


def downgrade() -> None:
    op.drop_index("ix_datasets_upload_status", table_name="datasets")
    op.drop_column("datasets", "score")
    op.drop_column("datasets", "upload_status")
