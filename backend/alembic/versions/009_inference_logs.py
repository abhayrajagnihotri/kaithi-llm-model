"""Inference logs table.

Revision ID: 009_inference_logs
Revises: 008_model_lifecycle
"""

from alembic import op
import sqlalchemy as sa

revision = "009_inference_logs"
down_revision = "008_model_lifecycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inference_logs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=True),
        sa.Column("model_registry_id", sa.String(length=36), nullable=True),
        sa.Column("model_name", sa.String(length=128), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("input_length", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_length", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "status",
            sa.Enum("success", "error", name="inference_status_enum"),
            nullable=False,
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("response_time_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_inference_logs_user_id", "inference_logs", ["user_id"])
    op.create_index("ix_inference_logs_model_registry_id", "inference_logs", ["model_registry_id"])
    op.create_index("ix_inference_logs_status", "inference_logs", ["status"])
    op.create_index("ix_inference_logs_created_at", "inference_logs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_inference_logs_created_at", table_name="inference_logs")
    op.drop_index("ix_inference_logs_status", table_name="inference_logs")
    op.drop_index("ix_inference_logs_model_registry_id", table_name="inference_logs")
    op.drop_index("ix_inference_logs_user_id", table_name="inference_logs")
    op.drop_table("inference_logs")
