"""Add private, conversation-scoped interactive games."""
from alembic import op
import sqlalchemy as sa

revision = "9cc6ea3d51b7"
down_revision = "4d01b2f851ed"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "games",
        sa.Column("seq", sa.Integer(), primary_key=True),
        sa.Column("id", sa.String(32), nullable=False, unique=True),
        sa.Column("client_id", sa.String(32), nullable=False),
        sa.Column("live_key", sa.String(64), unique=True),
        sa.Column("match_id", sa.Integer(), sa.ForeignKey("matches.id", ondelete="CASCADE")),
        sa.Column("campus_request_id", sa.String(32), sa.ForeignKey("campus_requests.id", ondelete="CASCADE")),
        sa.Column("inviter_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("invitee_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("round_no", sa.Integer(), nullable=False),
        sa.Column("round_count", sa.Integer(), nullable=False),
        sa.Column("phase", sa.String(12), nullable=False),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("plan", sa.JSON()),
        sa.Column("shared_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("(match_id IS NULL) <> (campus_request_id IS NULL)", name="ck_games_conversation"),
        sa.CheckConstraint("inviter_id <> invitee_id", name="ck_games_players"),
        sa.CheckConstraint("status IN ('pending','accepted','active','ready','completed','declined','withdrawn',"
                           "'cancelled','expired')", name="ck_games_status"),
        sa.UniqueConstraint("inviter_id", "client_id", name="uq_games_invitation"),
    )
    for name, columns in (
        ("ix_games_match_page", ["match_id", "seq"]),
        ("ix_games_campus_page", ["campus_request_id", "seq"]),
        ("ix_games_inviter_active", ["inviter_id", "expires_at"]),
        ("ix_games_invitee_active", ["invitee_id", "expires_at"]),
        ("ix_games_expiration", ["status", "expires_at"]),
        ("ix_games_closed_at", ["closed_at"]),
    ):
        op.create_index(name, "games", columns)
    op.create_table(
        "game_submissions",
        sa.Column("game_seq", sa.Integer(), sa.ForeignKey("games.seq", ondelete="CASCADE"), primary_key=True),
        sa.Column("round_no", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("step", sa.String(12), primary_key=True),
        sa.Column("body", sa.JSON(), nullable=False),
    )
    op.create_table(
        "game_operations",
        sa.Column("game_seq", sa.Integer(), sa.ForeignKey("games.seq", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("client_id", sa.String(32), primary_key=True),
        sa.Column("digest", sa.String(64), nullable=False),
    )
    op.create_table(
        "hidden_games",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("game_seq", sa.Integer(), sa.ForeignKey("games.seq", ondelete="CASCADE"), primary_key=True),
    )
    op.create_table(
        "game_notices",
        sa.Column("notification_id", sa.Integer(), sa.ForeignKey("notifications.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("game_seq", sa.Integer(), sa.ForeignKey("games.seq", ondelete="CASCADE"), nullable=False),
    )
    op.create_index("ix_game_notices_game_seq", "game_notices", ["game_seq"])
    op.create_table(
        "muted_campus_games",
        sa.Column("request_id", sa.String(32), sa.ForeignKey("campus_requests.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    )
    for table, column in (
        ("game_submissions", "user_id"),
        ("game_operations", "user_id"),
        ("hidden_games", "game_seq"),
        ("muted_campus_games", "user_id"),
    ):
        op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade():
    for table in ("muted_campus_games", "game_notices", "hidden_games", "game_operations", "game_submissions", "games"):
        op.drop_table(table)
