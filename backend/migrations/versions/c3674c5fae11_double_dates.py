"""Add private pairs, four-person groups and Double Date activities."""
from alembic import op
import sqlalchemy as sa

revision = "c3674c5fae11"
down_revision = "9cc6ea3d51b7"
branch_labels = None
depends_on = None


def upgrade():

    op.create_table('dd_invitations',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('sender_id', sa.Integer(), nullable=False),
        sa.Column('recipient_id', sa.Integer(), nullable=True),
        sa.Column('digest', sa.String(length=64), nullable=True),
        sa.Column('open_sender', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(length=12), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['recipient_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['sender_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('digest'),
        sa.UniqueConstraint('open_sender')
    )
    op.create_index(op.f('ix_dd_invitations_expires_at'), 'dd_invitations', ['expires_at'], unique=False)
    op.create_index(op.f('ix_dd_invitations_recipient_id'), 'dd_invitations', ['recipient_id'], unique=False)
    op.create_index(op.f('ix_dd_invitations_sender_id'), 'dd_invitations', ['sender_id'], unique=False)
    op.create_table('dd_pairs',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('campus_id', sa.Integer(), nullable=False),
        sa.Column('first_id', sa.Integer(), nullable=False),
        sa.Column('second_id', sa.Integer(), nullable=False),
        sa.Column('paused', sa.Boolean(), nullable=False),
        sa.Column('draft', sa.Integer(), nullable=True),
        sa.Column('published', sa.Integer(), nullable=True),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint('first_id < second_id', name='ck_dd_distinct_pair_members'),
        sa.ForeignKeyConstraint(['campus_id'], ['campuses.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['first_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['second_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_dd_pair_discovery', 'dd_pairs', ['campus_id', 'paused', 'id'], unique=False)
    op.create_index(op.f('ix_dd_pairs_closed_at'), 'dd_pairs', ['closed_at'], unique=False)
    op.create_index(op.f('ix_dd_pairs_first_id'), 'dd_pairs', ['first_id'], unique=False)
    op.create_index(op.f('ix_dd_pairs_second_id'), 'dd_pairs', ['second_id'], unique=False)
    op.create_table('dd_bookmarks',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('pair_id', sa.String(length=32), nullable=False),
        sa.Column('action', sa.String(length=8), nullable=False),
        sa.ForeignKeyConstraint(['pair_id'], ['dd_pairs.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'pair_id')
    )
    op.create_index(op.f('ix_dd_bookmarks_pair_id'), 'dd_bookmarks', ['pair_id'], unique=False)
    op.create_table('dd_groups',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('live_key', sa.String(length=65), nullable=True),
        sa.Column('first_pair', sa.String(length=32), nullable=False),
        sa.Column('second_pair', sa.String(length=32), nullable=False),
        sa.Column('first_version', sa.Integer(), nullable=False),
        sa.Column('second_version', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=12), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('pending','active','closed')", name='ck_dd_group_status'),
        sa.CheckConstraint('first_pair < second_pair', name='ck_dd_distinct_group_pairs'),
        sa.ForeignKeyConstraint(['first_pair'], ['dd_pairs.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['second_pair'], ['dd_pairs.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('live_key')
    )
    op.create_index(op.f('ix_dd_groups_closed_at'), 'dd_groups', ['closed_at'], unique=False)
    op.create_index(op.f('ix_dd_groups_expires_at'), 'dd_groups', ['expires_at'], unique=False)
    op.create_index(op.f('ix_dd_groups_first_pair'), 'dd_groups', ['first_pair'], unique=False)
    op.create_index(op.f('ix_dd_groups_second_pair'), 'dd_groups', ['second_pair'], unique=False)
    op.create_index(op.f('ix_dd_groups_status'), 'dd_groups', ['status'], unique=False)
    op.create_table('dd_interests',
        sa.Column('sender_pair', sa.String(length=32), nullable=False),
        sa.Column('target_pair', sa.String(length=32), nullable=False),
        sa.Column('sender_version', sa.Integer(), nullable=False),
        sa.Column('target_version', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=12), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('sender_pair != target_pair', name='ck_dd_distinct_interest_pairs'),
        sa.ForeignKeyConstraint(['sender_pair'], ['dd_pairs.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['target_pair'], ['dd_pairs.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('sender_pair', 'target_pair')
    )
    op.create_index('ix_dd_interest_target', 'dd_interests', ['target_pair', 'status'], unique=False)
    op.create_index(op.f('ix_dd_interests_expires_at'), 'dd_interests', ['expires_at'], unique=False)
    op.create_table('dd_pair_photos',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('pair_id', sa.String(length=32), nullable=False),
        sa.Column('uploader_id', sa.Integer(), nullable=False),
        sa.Column('photo', sa.LargeBinary(), nullable=False),
        sa.Column('byte_count', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['pair_id'], ['dd_pairs.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['uploader_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_dd_pair_photos_created_at'), 'dd_pair_photos', ['created_at'], unique=False)
    op.create_index(op.f('ix_dd_pair_photos_pair_id'), 'dd_pair_photos', ['pair_id'], unique=False)
    op.create_index(op.f('ix_dd_pair_photos_uploader_id'), 'dd_pair_photos', ['uploader_id'], unique=False)
    op.create_table('dd_pair_seats',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('pair_id', sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(['pair_id'], ['dd_pairs.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id')
    )
    op.create_index(op.f('ix_dd_pair_seats_pair_id'), 'dd_pair_seats', ['pair_id'], unique=False)
    op.create_table('dd_group_members',
        sa.Column('group_id', sa.String(length=32), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('confirmed', sa.Boolean(), nullable=False),
        sa.Column('muted', sa.Boolean(), nullable=False),
        sa.Column('archived', sa.Boolean(), nullable=False),
        sa.Column('read_through', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['group_id'], ['dd_groups.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('group_id', 'user_id')
    )
    op.create_index(op.f('ix_dd_group_members_user_id'), 'dd_group_members', ['user_id'], unique=False)
    op.create_table('dd_interest_approvals',
        sa.Column('sender_pair', sa.String(length=32), nullable=False),
        sa.Column('target_pair', sa.String(length=32), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['sender_pair', 'target_pair'], ['dd_interests.sender_pair', 'dd_interests.target_pair'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('sender_pair', 'target_pair', 'user_id')
    )
    op.create_index(op.f('ix_dd_interest_approvals_user_id'), 'dd_interest_approvals', ['user_id'], unique=False)
    op.create_table('dd_messages',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('group_id', sa.String(length=32), nullable=False),
        sa.Column('sender_id', sa.Integer(), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('kind', sa.String(length=8), nullable=False),
        sa.Column('client_id', sa.String(length=36), nullable=False),
        sa.Column('digest', sa.String(length=64), nullable=False),
        sa.Column('reply_to_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('edited_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('withdrawn_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['group_id'], ['dd_groups.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['reply_to_id'], ['dd_messages.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['sender_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('group_id', 'sender_id', 'client_id', name='uq_dd_message_send')
    )
    op.create_index('ix_dd_message_history', 'dd_messages', ['group_id', 'id'], unique=False)
    op.create_index(op.f('ix_dd_messages_reply_to_id'), 'dd_messages', ['reply_to_id'], unique=False)
    op.create_index(op.f('ix_dd_messages_sender_id'), 'dd_messages', ['sender_id'], unique=False)
    op.create_table('dd_pair_revisions',
        sa.Column('pair_id', sa.String(length=32), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('content', sa.JSON(), nullable=False),
        sa.Column('photo_id', sa.String(length=32), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['pair_id'], ['dd_pairs.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['photo_id'], ['dd_pair_photos.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('pair_id', 'version')
    )
    op.create_index(op.f('ix_dd_pair_revisions_photo_id'), 'dd_pair_revisions', ['photo_id'], unique=False)
    op.create_table('dd_plans',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('group_id', sa.String(length=32), nullable=False),
        sa.Column('live_key', sa.String(length=32), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=12), nullable=False),
        sa.Column('saved', sa.Boolean(), nullable=False),
        sa.Column('shared_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['group_id'], ['dd_groups.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('live_key')
    )
    op.create_index(op.f('ix_dd_plans_created_at'), 'dd_plans', ['created_at'], unique=False)
    op.create_index(op.f('ix_dd_plans_group_id'), 'dd_plans', ['group_id'], unique=False)
    op.create_table('dd_vibes',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('group_id', sa.String(length=32), nullable=False),
        sa.Column('live_key', sa.String(length=32), nullable=True),
        sa.Column('questions', sa.JSON(), nullable=False),
        sa.Column('status', sa.String(length=12), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['group_id'], ['dd_groups.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('live_key')
    )
    op.create_index(op.f('ix_dd_vibes_created_at'), 'dd_vibes', ['created_at'], unique=False)
    op.create_index(op.f('ix_dd_vibes_expires_at'), 'dd_vibes', ['expires_at'], unique=False)
    op.create_index(op.f('ix_dd_vibes_group_id'), 'dd_vibes', ['group_id'], unique=False)
    op.create_table('dd_media_reports',
        sa.Column('report_id', sa.Integer(), nullable=False),
        sa.Column('message_id', sa.Integer(), nullable=True),
        sa.Column('photo_id', sa.String(length=32), nullable=True),
        sa.ForeignKeyConstraint(['message_id'], ['dd_messages.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['photo_id'], ['dd_pair_photos.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['report_id'], ['reports.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('report_id')
    )
    op.create_index(op.f('ix_dd_media_reports_message_id'), 'dd_media_reports', ['message_id'], unique=False)
    op.create_index(op.f('ix_dd_media_reports_photo_id'), 'dd_media_reports', ['photo_id'], unique=False)
    op.create_table('dd_message_hides',
        sa.Column('message_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['message_id'], ['dd_messages.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('message_id', 'user_id')
    )
    op.create_index(op.f('ix_dd_message_hides_user_id'), 'dd_message_hides', ['user_id'], unique=False)
    op.create_table('dd_notices',
        sa.Column('notification_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('group_id', sa.String(length=32), nullable=True),
        sa.Column('pair_id', sa.String(length=32), nullable=True),
        sa.Column('invitation_id', sa.String(length=32), nullable=True),
        sa.Column('message_id', sa.Integer(), nullable=True),
        sa.Column('dedupe', sa.String(length=100), nullable=False),
        sa.ForeignKeyConstraint(['group_id'], ['dd_groups.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['invitation_id'], ['dd_invitations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['message_id'], ['dd_messages.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['notification_id'], ['notifications.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['pair_id'], ['dd_pairs.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('notification_id'),
        sa.UniqueConstraint('user_id', 'dedupe', name='uq_dd_notice')
    )
    op.create_index(op.f('ix_dd_notices_group_id'), 'dd_notices', ['group_id'], unique=False)
    op.create_index(op.f('ix_dd_notices_invitation_id'), 'dd_notices', ['invitation_id'], unique=False)
    op.create_index(op.f('ix_dd_notices_message_id'), 'dd_notices', ['message_id'], unique=False)
    op.create_index(op.f('ix_dd_notices_pair_id'), 'dd_notices', ['pair_id'], unique=False)
    op.create_index(op.f('ix_dd_notices_user_id'), 'dd_notices', ['user_id'], unique=False)
    op.create_table('dd_pair_approvals',
        sa.Column('pair_id', sa.String(length=32), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['pair_id', 'version'], ['dd_pair_revisions.pair_id', 'dd_pair_revisions.version'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('pair_id', 'version', 'user_id')
    )
    op.create_index(op.f('ix_dd_pair_approvals_user_id'), 'dd_pair_approvals', ['user_id'], unique=False)
    op.create_table('dd_plan_preferences',
        sa.Column('plan_id', sa.String(length=32), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('choices', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['plan_id'], ['dd_plans.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('plan_id', 'user_id')
    )
    op.create_index(op.f('ix_dd_plan_preferences_user_id'), 'dd_plan_preferences', ['user_id'], unique=False)
    op.create_table('dd_plan_revisions',
        sa.Column('plan_id', sa.String(length=32), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('proposal', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['plan_id'], ['dd_plans.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('plan_id', 'version')
    )
    op.create_table('dd_reactions',
        sa.Column('message_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('emoji', sa.String(length=12), nullable=False),
        sa.ForeignKeyConstraint(['message_id'], ['dd_messages.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('message_id', 'user_id')
    )
    op.create_index(op.f('ix_dd_reactions_user_id'), 'dd_reactions', ['user_id'], unique=False)
    op.create_table('dd_vibe_answers',
        sa.Column('vibe_id', sa.String(length=32), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('choices', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['vibe_id'], ['dd_vibes.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('vibe_id', 'user_id')
    )
    op.create_index(op.f('ix_dd_vibe_answers_user_id'), 'dd_vibe_answers', ['user_id'], unique=False)
    op.create_table('dd_voice',
        sa.Column('message_id', sa.Integer(), nullable=False),
        sa.Column('uploader_id', sa.Integer(), nullable=False),
        sa.Column('audio', sa.LargeBinary(), nullable=False),
        sa.Column('byte_count', sa.Integer(), nullable=False),
        sa.Column('duration_ms', sa.Integer(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['message_id'], ['dd_messages.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['uploader_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('message_id')
    )
    op.create_index(op.f('ix_dd_voice_expires_at'), 'dd_voice', ['expires_at'], unique=False)
    op.create_index(op.f('ix_dd_voice_uploader_id'), 'dd_voice', ['uploader_id'], unique=False)
    op.create_table('dd_plan_approvals',
        sa.Column('plan_id', sa.String(length=32), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['plan_id', 'version'], ['dd_plan_revisions.plan_id', 'dd_plan_revisions.version'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('plan_id', 'version', 'user_id')
    )
    op.create_index(op.f('ix_dd_plan_approvals_user_id'), 'dd_plan_approvals', ['user_id'], unique=False)



def downgrade():

    op.drop_index(op.f('ix_dd_plan_approvals_user_id'), table_name='dd_plan_approvals')
    op.drop_table('dd_plan_approvals')
    op.drop_index(op.f('ix_dd_voice_uploader_id'), table_name='dd_voice')
    op.drop_index(op.f('ix_dd_voice_expires_at'), table_name='dd_voice')
    op.drop_table('dd_voice')
    op.drop_index(op.f('ix_dd_vibe_answers_user_id'), table_name='dd_vibe_answers')
    op.drop_table('dd_vibe_answers')
    op.drop_index(op.f('ix_dd_reactions_user_id'), table_name='dd_reactions')
    op.drop_table('dd_reactions')
    op.drop_table('dd_plan_revisions')
    op.drop_index(op.f('ix_dd_plan_preferences_user_id'), table_name='dd_plan_preferences')
    op.drop_table('dd_plan_preferences')
    op.drop_index(op.f('ix_dd_pair_approvals_user_id'), table_name='dd_pair_approvals')
    op.drop_table('dd_pair_approvals')
    op.drop_index(op.f('ix_dd_notices_user_id'), table_name='dd_notices')
    op.drop_index(op.f('ix_dd_notices_pair_id'), table_name='dd_notices')
    op.drop_index(op.f('ix_dd_notices_message_id'), table_name='dd_notices')
    op.drop_index(op.f('ix_dd_notices_invitation_id'), table_name='dd_notices')
    op.drop_index(op.f('ix_dd_notices_group_id'), table_name='dd_notices')
    op.drop_table('dd_notices')
    op.drop_index(op.f('ix_dd_message_hides_user_id'), table_name='dd_message_hides')
    op.drop_table('dd_message_hides')
    op.drop_index(op.f('ix_dd_media_reports_photo_id'), table_name='dd_media_reports')
    op.drop_index(op.f('ix_dd_media_reports_message_id'), table_name='dd_media_reports')
    op.drop_table('dd_media_reports')
    op.drop_index(op.f('ix_dd_vibes_group_id'), table_name='dd_vibes')
    op.drop_index(op.f('ix_dd_vibes_expires_at'), table_name='dd_vibes')
    op.drop_index(op.f('ix_dd_vibes_created_at'), table_name='dd_vibes')
    op.drop_table('dd_vibes')
    op.drop_index(op.f('ix_dd_plans_group_id'), table_name='dd_plans')
    op.drop_index(op.f('ix_dd_plans_created_at'), table_name='dd_plans')
    op.drop_table('dd_plans')
    op.drop_index(op.f('ix_dd_pair_revisions_photo_id'), table_name='dd_pair_revisions')
    op.drop_table('dd_pair_revisions')
    op.drop_index(op.f('ix_dd_messages_sender_id'), table_name='dd_messages')
    op.drop_index(op.f('ix_dd_messages_reply_to_id'), table_name='dd_messages')
    op.drop_index('ix_dd_message_history', table_name='dd_messages')
    op.drop_table('dd_messages')
    op.drop_index(op.f('ix_dd_interest_approvals_user_id'), table_name='dd_interest_approvals')
    op.drop_table('dd_interest_approvals')
    op.drop_index(op.f('ix_dd_group_members_user_id'), table_name='dd_group_members')
    op.drop_table('dd_group_members')
    op.drop_index(op.f('ix_dd_pair_seats_pair_id'), table_name='dd_pair_seats')
    op.drop_table('dd_pair_seats')
    op.drop_index(op.f('ix_dd_pair_photos_uploader_id'), table_name='dd_pair_photos')
    op.drop_index(op.f('ix_dd_pair_photos_pair_id'), table_name='dd_pair_photos')
    op.drop_index(op.f('ix_dd_pair_photos_created_at'), table_name='dd_pair_photos')
    op.drop_table('dd_pair_photos')
    op.drop_index(op.f('ix_dd_interests_expires_at'), table_name='dd_interests')
    op.drop_index('ix_dd_interest_target', table_name='dd_interests')
    op.drop_table('dd_interests')
    op.drop_index(op.f('ix_dd_groups_status'), table_name='dd_groups')
    op.drop_index(op.f('ix_dd_groups_second_pair'), table_name='dd_groups')
    op.drop_index(op.f('ix_dd_groups_first_pair'), table_name='dd_groups')
    op.drop_index(op.f('ix_dd_groups_expires_at'), table_name='dd_groups')
    op.drop_index(op.f('ix_dd_groups_closed_at'), table_name='dd_groups')
    op.drop_table('dd_groups')
    op.drop_index(op.f('ix_dd_bookmarks_pair_id'), table_name='dd_bookmarks')
    op.drop_table('dd_bookmarks')
    op.drop_index(op.f('ix_dd_pairs_second_id'), table_name='dd_pairs')
    op.drop_index(op.f('ix_dd_pairs_first_id'), table_name='dd_pairs')
    op.drop_index(op.f('ix_dd_pairs_closed_at'), table_name='dd_pairs')
    op.drop_index('ix_dd_pair_discovery', table_name='dd_pairs')
    op.drop_table('dd_pairs')
    op.drop_index(op.f('ix_dd_invitations_sender_id'), table_name='dd_invitations')
    op.drop_index(op.f('ix_dd_invitations_recipient_id'), table_name='dd_invitations')
    op.drop_index(op.f('ix_dd_invitations_expires_at'), table_name='dd_invitations')
    op.drop_table('dd_invitations')
