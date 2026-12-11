"""Add persistent release controls without modifying existing records."""

from alembic import op
import sqlalchemy as sa

revision = "a3e61d24b710"
down_revision = "9a25ebd7c163"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "feature_overrides",
        sa.Column("scope_id", sa.Integer, nullable=False),
        sa.Column("feature", sa.String(40), nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False),
        sa.PrimaryKeyConstraint("scope_id", "feature"),
    )


def downgrade():
    op.drop_table("feature_overrides")
