"""Track which incoming likes their recipient has opened."""

import sqlalchemy as sa
from alembic import op

revision = "a2f0e016ac42"
down_revision = "393ae759267e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("swipes", sa.Column("seen_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("swipes", "seen_at")
