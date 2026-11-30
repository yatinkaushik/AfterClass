"""Add rich profiles and protected voice recordings."""
import sqlalchemy as sa
from alembic import op

revision = "a66170ae5c01"
down_revision = "f1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("profiles", sa.Column("poll_json", sa.JSON(), nullable=True))
    op.add_column("swipes", sa.Column("poll_context_json", sa.JSON(), nullable=True))
    op.add_column("reports", sa.Column("voice_id", sa.String(32), nullable=True))
    op.create_table(
        "profile_voices",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("id", sa.String(32), nullable=False, unique=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("audio", sa.LargeBinary(), nullable=False),
    )


def downgrade():
    op.drop_table("profile_voices")
    op.drop_column("reports", "voice_id")
    op.drop_column("swipes", "poll_context_json")
    op.drop_column("profiles", "poll_json")
