"""Add independent campus availability, events and scoped requests."""
from alembic import op
import sqlalchemy as sa

revision = "e83b0ca91703"
down_revision = "d72a9cc80b02"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "campus_listings",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("kind", sa.String(16), primary_key=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paused", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_campus_listings_expires_at", "campus_listings", ["expires_at"])
    op.create_table(
        "campus_events",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("campus_id", sa.Integer(), sa.ForeignKey("campuses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("submitted_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("venue", sa.String(160), nullable=False),
        sa.Column("official_url", sa.String(500), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("fictional", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_campus_event_directory", "campus_events", ["campus_id", "status", "starts_at"])
    op.create_table(
        "event_interests",
        sa.Column("event_id", sa.String(32), sa.ForeignKey("campus_events.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("discoverable", sa.Boolean(), nullable=False),
        sa.Column("intention", sa.String(12), nullable=False),
    )
    op.create_index("ix_event_interests_user_id", "event_interests", ["user_id"])
    op.create_table(
        "campus_requests",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("sender_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recipient_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("pair_key", sa.String(45), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("event_id", sa.String(32), sa.ForeignKey("campus_events.id", ondelete="CASCADE")),
        sa.Column("topic", sa.String(100), nullable=False),
        sa.Column("intention", sa.String(12), nullable=False),
        sa.Column("intro", sa.String(240), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for field in ("sender_id", "recipient_id", "event_id"):
        op.create_index(f"ix_campus_requests_{field}", "campus_requests", [field])
    op.create_index("ix_campus_request_pair", "campus_requests", ["pair_key", "created_at"])
    op.create_index("ix_campus_request_expiry", "campus_requests", ["status", "expires_at"])
    op.create_table(
        "campus_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("request_id", sa.String(32), sa.ForeignKey("campus_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sender_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("client_id", sa.String(36), nullable=False),
        sa.Column("content", sa.String(1000), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("request_id", "sender_id", "client_id", name="uq_campus_message_client"),
    )
    op.create_index("ix_campus_messages_request_id", "campus_messages", ["request_id"])


def downgrade():
    for table in ("campus_messages", "campus_requests", "event_interests", "campus_events", "campus_listings"):
        op.drop_table(table)
