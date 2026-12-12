"""Verified email timestamp and private crush labels."""
from alembic import op
import sqlalchemy as sa

revision = "d7e4a326b501"
down_revision = "c2d6a8f11740"
branch_labels = None
depends_on = None


def upgrade():
    # Development bootstrap can already have created the current tables.
    inspector = sa.inspect(op.get_bind())
    if "email_verified_at" not in {c["name"] for c in inspector.get_columns("users")}:
        op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True)))
    if "private_label" not in {c["name"] for c in inspector.get_columns("secret_crushes")}:
        op.add_column("secret_crushes", sa.Column("private_label", sa.String(80)))


def downgrade():
    op.drop_column("secret_crushes", "private_label")
    op.drop_column("users", "email_verified_at")
