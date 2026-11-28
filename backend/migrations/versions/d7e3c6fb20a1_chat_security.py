"""Add session invalidation and idempotent chat sends."""

import sqlalchemy as sa
from alembic import op

revision = "d7e3c6fb20a1"
down_revision = "a2f0e016ac42"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("session_version", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("messages", sa.Column("client_id", sa.String(36), nullable=True))
    op.add_column("messages", sa.Column("receipt_shared", sa.Boolean(), nullable=False, server_default="0"))
    op.create_index("uq_message_client_id", "messages", ["match_id", "sender_id", "client_id"], unique=True)


def downgrade() -> None:
    op.drop_index("uq_message_client_id", table_name="messages")
    op.drop_column("messages", "receipt_shared")
    op.drop_column("messages", "client_id")
    op.drop_column("users", "session_version")
