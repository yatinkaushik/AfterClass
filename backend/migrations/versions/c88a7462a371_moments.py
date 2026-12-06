"""Add temporary Campus Moments and private interactions."""
from alembic import op
import sqlalchemy as sa

revision = "c88a7462a371"
down_revision = "c3674c5fae11"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('moment_mutes',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('author_id', sa.Integer(), nullable=False),
        sa.CheckConstraint('user_id <> author_id', name='ck_moment_mute_other'),
        sa.ForeignKeyConstraint(['author_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'author_id')
    )
    op.create_index(op.f('ix_moment_mutes_author_id'), 'moment_mutes', ['author_id'], unique=False)
    op.create_table('moment_preferences',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('enabled', sa.Boolean(), nullable=False),
        sa.Column('archive', sa.Boolean(), nullable=False),
        sa.Column('poll_updates', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id')
    )
    op.create_table('moments',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('author_id', sa.Integer(), nullable=False),
        sa.Column('campus_id', sa.Integer(), nullable=False),
        sa.Column('client_id', sa.String(length=36), nullable=False),
        sa.Column('digest', sa.String(length=64), nullable=False),
        sa.Column('kind', sa.String(length=12), nullable=False),
        sa.Column('category', sa.String(length=24), nullable=False),
        sa.Column('audience', sa.String(length=12), nullable=False),
        sa.Column('status', sa.String(length=12), nullable=False),
        sa.Column('poll_notified', sa.Boolean(), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('content', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("audience IN ('matches','campus','selected')", name='ck_moment_audience'),
        sa.CheckConstraint("kind IN ('text','photo','poll','music','activity')", name='ck_moment_kind'),
        sa.CheckConstraint("status IN ('active','expired','deleted','restricted')", name='ck_moment_status'),
        sa.ForeignKeyConstraint(['author_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['campus_id'], ['campuses.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('author_id', 'client_id', name='uq_moment_publish')
    )
    op.create_index('ix_moments_author_expiry', 'moments', ['author_id', 'status', 'expires_at'], unique=False)
    op.create_index('ix_moments_campus_feed', 'moments', ['campus_id', 'status', 'created_at', 'id'], unique=False)
    op.create_index(op.f('ix_moments_closed_at'), 'moments', ['closed_at'], unique=False)
    op.create_index(op.f('ix_moments_expires_at'), 'moments', ['expires_at'], unique=False)
    op.create_table('moment_media',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('moment_id', sa.String(length=32), nullable=True),
        sa.Column('owner_id', sa.Integer(), nullable=False),
        sa.Column('image', sa.LargeBinary(), nullable=False),
        sa.Column('byte_count', sa.Integer(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['moment_id'], ['moments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('moment_id')
    )
    op.create_index(op.f('ix_moment_media_expires_at'), 'moment_media', ['expires_at'], unique=False)
    op.create_index(op.f('ix_moment_media_owner_id'), 'moment_media', ['owner_id'], unique=False)
    op.create_table('moment_notices',
        sa.Column('notification_id', sa.Integer(), nullable=False),
        sa.Column('moment_id', sa.String(length=32), nullable=False),
        sa.Column('actor_id', sa.Integer(), nullable=True),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['moment_id'], ['moments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['notification_id'], ['notifications.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('notification_id')
    )
    op.create_index(op.f('ix_moment_notices_actor_id'), 'moment_notices', ['actor_id'], unique=False)
    op.create_index(op.f('ix_moment_notices_moment_id'), 'moment_notices', ['moment_id'], unique=False)
    op.create_table('moment_options',
        sa.Column('moment_id', sa.String(length=32), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('label', sa.String(length=80), nullable=False),
        sa.ForeignKeyConstraint(['moment_id'], ['moments.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('moment_id', 'position')
    )
    op.create_table('moment_reactions',
        sa.Column('moment_id', sa.String(length=32), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('value', sa.String(length=16), nullable=True),
        sa.Column('notified', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['moment_id'], ['moments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('moment_id', 'user_id')
    )
    op.create_index(op.f('ix_moment_reactions_user_id'), 'moment_reactions', ['user_id'], unique=False)
    op.create_table('moment_reports',
        sa.Column('report_id', sa.Integer(), nullable=False),
        sa.Column('moment_id', sa.String(length=32), nullable=True),
        sa.Column('snapshot', sa.JSON(), nullable=False),
        sa.Column('image', sa.LargeBinary(), nullable=True),
        sa.Column('byte_count', sa.Integer(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['moment_id'], ['moments.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['report_id'], ['reports.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('report_id')
    )
    op.create_index(op.f('ix_moment_reports_expires_at'), 'moment_reports', ['expires_at'], unique=False)
    op.create_index(op.f('ix_moment_reports_moment_id'), 'moment_reports', ['moment_id'], unique=False)
    op.create_table('moment_viewer_states',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('moment_id', sa.String(length=32), nullable=False),
        sa.Column('seen', sa.Boolean(), nullable=False),
        sa.Column('saved', sa.Boolean(), nullable=False),
        sa.Column('hidden', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['moment_id'], ['moments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'moment_id')
    )
    op.create_index('ix_moment_viewer_saved', 'moment_viewer_states', ['user_id', 'saved', 'moment_id'], unique=False)
    op.create_index(op.f('ix_moment_viewer_states_moment_id'), 'moment_viewer_states', ['moment_id'], unique=False)
    op.create_table('moment_audience',
        sa.Column('moment_id', sa.String(length=32), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('match_id', sa.Integer(), nullable=True),
        sa.Column('campus_request_id', sa.String(length=32), nullable=True),
        sa.CheckConstraint('(match_id IS NULL) <> (campus_request_id IS NULL)', name='ck_moment_audience_connection'),
        sa.ForeignKeyConstraint(['campus_request_id'], ['campus_requests.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['match_id'], ['matches.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['moment_id'], ['moments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('moment_id', 'user_id')
    )
    op.create_index(op.f('ix_moment_audience_campus_request_id'), 'moment_audience', ['campus_request_id'], unique=False)
    op.create_index(op.f('ix_moment_audience_match_id'), 'moment_audience', ['match_id'], unique=False)
    op.create_index(op.f('ix_moment_audience_user_id'), 'moment_audience', ['user_id'], unique=False)
    op.create_table('moment_votes',
        sa.Column('moment_id', sa.String(length=32), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['moment_id', 'position'], ['moment_options.moment_id', 'moment_options.position'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('moment_id', 'user_id')
    )
    op.create_index(op.f('ix_moment_votes_user_id'), 'moment_votes', ['user_id'], unique=False)
    op.create_table('moment_replies',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('message_id', sa.Integer(), nullable=True),
        sa.Column('campus_message_id', sa.Integer(), nullable=True),
        sa.Column('moment_id', sa.String(length=32), nullable=True),
        sa.CheckConstraint('(message_id IS NULL) <> (campus_message_id IS NULL)', name='ck_moment_reply_scope'),
        sa.ForeignKeyConstraint(['campus_message_id'], ['campus_messages.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['message_id'], ['messages.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['moment_id'], ['moments.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('campus_message_id'),
        sa.UniqueConstraint('message_id')
    )
    op.create_index(op.f('ix_moment_replies_moment_id'), 'moment_replies', ['moment_id'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_moment_replies_moment_id'), table_name='moment_replies')
    op.drop_table('moment_replies')
    op.drop_index(op.f('ix_moment_votes_user_id'), table_name='moment_votes')
    op.drop_table('moment_votes')
    op.drop_index(op.f('ix_moment_audience_user_id'), table_name='moment_audience')
    op.drop_index(op.f('ix_moment_audience_match_id'), table_name='moment_audience')
    op.drop_index(op.f('ix_moment_audience_campus_request_id'), table_name='moment_audience')
    op.drop_table('moment_audience')
    op.drop_index(op.f('ix_moment_viewer_states_moment_id'), table_name='moment_viewer_states')
    op.drop_index('ix_moment_viewer_saved', table_name='moment_viewer_states')
    op.drop_table('moment_viewer_states')
    op.drop_index(op.f('ix_moment_reports_moment_id'), table_name='moment_reports')
    op.drop_index(op.f('ix_moment_reports_expires_at'), table_name='moment_reports')
    op.drop_table('moment_reports')
    op.drop_index(op.f('ix_moment_reactions_user_id'), table_name='moment_reactions')
    op.drop_table('moment_reactions')
    op.drop_table('moment_options')
    op.drop_index(op.f('ix_moment_notices_moment_id'), table_name='moment_notices')
    op.drop_index(op.f('ix_moment_notices_actor_id'), table_name='moment_notices')
    op.drop_table('moment_notices')
    op.drop_index(op.f('ix_moment_media_owner_id'), table_name='moment_media')
    op.drop_index(op.f('ix_moment_media_expires_at'), table_name='moment_media')
    op.drop_table('moment_media')
    op.drop_index(op.f('ix_moments_expires_at'), table_name='moments')
    op.drop_index(op.f('ix_moments_closed_at'), table_name='moments')
    op.drop_index('ix_moments_campus_feed', table_name='moments')
    op.drop_index('ix_moments_author_expiry', table_name='moments')
    op.drop_table('moments')
    op.drop_table('moment_preferences')
    op.drop_index(op.f('ix_moment_mutes_author_id'), table_name='moment_mutes')
    op.drop_table('moment_mutes')
