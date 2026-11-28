"""Add mutual Blind Match queueing, retries and anonymous blocks."""

import sqlalchemy as sa
from alembic import op

revision = "cb34a0972f18"
down_revision = "d7e3c6fb20a1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "blind_match_queue",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.add_column("blind_match_sessions", sa.Column("compatibility_json", sa.JSON(), nullable=True))
    op.add_column("blind_match_sessions", sa.Column("mutual_queue", sa.Boolean(), nullable=False, server_default="0"))
    op.add_column("blind_match_messages", sa.Column("client_id", sa.String(36), nullable=True))
    op.create_index("uq_blind_send", "blind_match_messages", ["session_id", "sender_id", "client_id"], unique=True)
    op.add_column("blocks", sa.Column("anonymous", sa.Boolean(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("blocks", "anonymous")
    op.drop_index("uq_blind_send", table_name="blind_match_messages")
    op.drop_column("blind_match_messages", "client_id")
    op.drop_column("blind_match_sessions", "mutual_queue")
    op.drop_column("blind_match_sessions", "compatibility_json")
    op.drop_table("blind_match_queue")
