"""Store a stable candidate and response for each campus week."""

import sqlalchemy as sa
from alembic import op

revision = "e8cc2a81be92"
down_revision = "cb34a0972f18"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # App startup calls metadata.create_all before Alembic. Validate and adopt
    # that additive table when startup created it on an existing local database.
    inspector = sa.inspect(op.get_bind())
    if inspector.has_table("weekly_picks"):
        columns = {column["name"] for column in inspector.get_columns("weekly_picks")}
        primary_key = set(inspector.get_pk_constraint("weekly_picks")["constrained_columns"] or [])
        if columns != {"user_id", "week_start", "candidate_id", "decision"} or primary_key != {"user_id", "week_start"}:
            raise RuntimeError("Existing weekly_picks table has an unexpected schema; refusing to alter it.")
        return
    op.create_table(
        "weekly_picks",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("week_start", sa.Date(), primary_key=True),
        sa.Column("candidate_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("decision", sa.String(8), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("weekly_picks")
