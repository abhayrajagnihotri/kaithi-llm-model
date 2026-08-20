"""Translation history table for AI Translate dashboard.

Revision ID: 013_translation_history
Revises: 012_gpu_lifecycle
"""

from alembic import op
import sqlalchemy as sa

revision = "013_translation_history"
down_revision = "012_gpu_lifecycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "translation_history",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column(
            "input_type",
            sa.Enum("IMAGE", "TEXT", "BOTH", name="translation_input_type_enum"),
            nullable=False,
        ),
        sa.Column("kaithi_text", sa.Text(), nullable=True),
        sa.Column("ocr_text", sa.Text(), nullable=True),
        sa.Column("hindi_text", sa.Text(), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_translation_history_user_id", "translation_history", ["user_id"])
    op.create_index("ix_translation_history_input_type", "translation_history", ["input_type"])
    op.create_index("ix_translation_history_created_at", "translation_history", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_translation_history_created_at", table_name="translation_history")
    op.drop_index("ix_translation_history_input_type", table_name="translation_history")
    op.drop_index("ix_translation_history_user_id", table_name="translation_history")
    op.drop_table("translation_history")
    op.execute("DROP TYPE IF EXISTS translation_input_type_enum")
