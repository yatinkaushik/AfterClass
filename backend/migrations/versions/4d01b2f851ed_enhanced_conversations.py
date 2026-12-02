"""Add private conversation preferences, interactions and bounded voice storage."""
from alembic import op
import sqlalchemy as sa

revision = "4d01b2f851ed"
down_revision = "e83b0ca91703"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("messages", sa.Column("send_digest", sa.String(64)))
    op.add_column("messages", sa.Column("reply_to_id", sa.Integer()))
    op.add_column("messages", sa.Column("opening_question", sa.String(180)))
    op.add_column("messages", sa.Column("edited_at", sa.DateTime(timezone=True)))
    op.add_column("messages", sa.Column("withdrawn_at", sa.DateTime(timezone=True)))
    op.add_column("notifications", sa.Column("chat_message_id", sa.Integer()))
    op.add_column("reports", sa.Column("chat_message_id", sa.Integer()))
    op.create_index("ix_notifications_chat_message_id", "notifications", ["chat_message_id"])
    op.create_index("ix_messages_match_page", "messages", ["match_id", "id"])
    op.create_table(
        "conversation_settings",
        sa.Column("match_id", sa.Integer(), sa.ForeignKey("matches.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("muted", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("archived", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("marked_unread", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("reminder_hours", sa.Integer()),
        sa.Column("reminder_due_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_conversation_settings_user_id", "conversation_settings", ["user_id"])
    op.create_index("ix_conversation_reminders_due", "conversation_settings", ["reminder_due_at"])
    op.create_table(
        "chat_preferences",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("opening_moves", sa.JSON(), nullable=False),
        sa.Column("match_note", sa.String(280)),
    )
    op.create_table(
        "message_reactions",
        sa.Column("message_id", sa.Integer(), sa.ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("emoji", sa.String(12), nullable=False),
    )
    op.create_index("ix_message_reactions_user_id", "message_reactions", ["user_id"])
    op.create_table(
        "hidden_messages",
        sa.Column("message_id", sa.Integer(), sa.ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_index("ix_hidden_messages_user_id", "hidden_messages", ["user_id"])
    op.create_table(
        "chat_voice",
        sa.Column("message_id", sa.Integer(), sa.ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("sender_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("audio", sa.LargeBinary(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("byte_count", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_chat_voice_sender_id", "chat_voice", ["sender_id"])
    op.create_index("ix_chat_voice_expires_at", "chat_voice", ["expires_at"])
    op.create_table(
        "chat_report_evidence",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("reporter_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("text", sa.Text()),
        sa.Column("audio", sa.LargeBinary()),
        sa.Column("byte_count", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_chat_report_evidence_reporter_id", "chat_report_evidence", ["reporter_id"])
    op.create_index("ix_chat_report_evidence_expires_at", "chat_report_evidence", ["expires_at"])


def downgrade():
    for table in ("chat_report_evidence", "chat_voice", "hidden_messages", "message_reactions",
                  "chat_preferences", "conversation_settings"):
        op.drop_table(table)
    op.drop_index("ix_notifications_chat_message_id", table_name="notifications")
    op.drop_index("ix_messages_match_page", table_name="messages")
    for column in ("withdrawn_at", "edited_at", "opening_question", "reply_to_id", "send_digest"):
        op.drop_column("messages", column)
    op.drop_column("notifications", "chat_message_id")
    op.drop_column("reports", "chat_message_id")
