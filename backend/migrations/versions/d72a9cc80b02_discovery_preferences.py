"""Add optional discovery preferences and one daily recommendation per viewer."""
from alembic import op
import sqlalchemy as sa

revision = "d72a9cc80b02"
down_revision = "a66170ae5c01"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('campuses', sa.Column('timezone_name', sa.String(64), nullable=False, server_default='Asia/Kolkata'))
    op.add_column("profiles", sa.Column("discovery_json", sa.JSON(), nullable=True))
    op.add_column("profiles", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("swipes", sa.Column("second_chance_dismissed", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_profiles_completed_at", "profiles", ["completed_at"])
    op.create_index("ix_reports_reporter_target", "reports", ["reporter_id", "reported_user_id"])
    op.create_table(
        "daily_recommendations",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("candidate_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("recent_ids", sa.JSON(), nullable=False),
    )


def downgrade():
    op.drop_table("daily_recommendations")
    op.drop_index("ix_reports_reporter_target", table_name="reports")
    op.drop_index("ix_profiles_completed_at", table_name="profiles")
    op.drop_column("swipes", "second_chance_dismissed")
    op.drop_column("profiles", "completed_at")
    op.drop_column("profiles", "discovery_json")
    op.drop_column("campuses", "timezone_name")
