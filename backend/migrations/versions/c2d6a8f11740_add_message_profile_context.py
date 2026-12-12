"""Add live-authorized profile context to initial chat comments.

Revision ID: c2d6a8f11740
Revises: a3e61d24b710
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c2d6a8f11740"
down_revision: Union[str, Sequence[str], None] = "a3e61d24b710"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("messages")}
    if "profile_context_json" not in columns:
        op.add_column("messages", sa.Column("profile_context_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("messages")}
    if "profile_context_json" in columns:
        op.drop_column("messages", "profile_context_json")
