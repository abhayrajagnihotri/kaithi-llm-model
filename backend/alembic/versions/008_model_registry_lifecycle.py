"""Model registry lifecycle columns and DEPLOYED / EVALUATION_PENDING statuses.

Revision ID: 008_model_lifecycle
Revises: 007_evaluation
"""

from alembic import op
import sqlalchemy as sa

revision = "008_model_lifecycle"
down_revision = "007_evaluation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    op.add_column("model_registry", sa.Column("dataset_version", sa.String(length=64), nullable=True))
    op.add_column(
        "model_registry",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "model_registry",
        sa.Column("deployed_at", sa.DateTime(timezone=True), nullable=True),
    )

    if bind.dialect.name == "postgresql":
        for value in ("EVALUATION_PENDING", "DEPLOYED"):
            op.execute(
                f"ALTER TYPE model_registry_status_enum ADD VALUE IF NOT EXISTS '{value}'"
            )


def downgrade() -> None:
    op.drop_column("model_registry", "deployed_at")
    op.drop_column("model_registry", "updated_at")
    op.drop_column("model_registry", "dataset_version")
