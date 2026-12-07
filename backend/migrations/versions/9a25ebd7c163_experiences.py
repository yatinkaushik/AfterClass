"""Add private music and date experience records."""
from alembic import op
import sqlalchemy as sa

revision = "9a25ebd7c163"
down_revision = "c88a7462a371"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('exp_playlists',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('match_id', sa.Integer(), nullable=False),
        sa.Column('owner_id', sa.Integer(), nullable=False),
        sa.Column('client_id', sa.String(length=32), nullable=False),
        sa.Column('digest', sa.String(length=64), nullable=False),
        sa.Column('title', sa.String(length=80), nullable=False),
        sa.Column('description', sa.String(length=280), nullable=False),
        sa.Column('status', sa.String(length=12), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('active','archived','closed')", name='ck_exp_playlist_status'),
        sa.ForeignKeyConstraint(['match_id'], ['matches.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('owner_id', 'client_id', name='uq_exp_playlist_request')
    )
    op.create_index('ix_exp_playlist_match_status', 'exp_playlists', ['match_id', 'status', 'updated_at'], unique=False)
    op.create_index(op.f('ix_exp_playlists_updated_at'), 'exp_playlists', ['updated_at'], unique=False)
    op.create_table('exp_playlist_tracks',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('playlist_id', sa.String(length=32), nullable=False),
        sa.Column('author_id', sa.Integer(), nullable=False),
        sa.Column('client_id', sa.String(length=32), nullable=False),
        sa.Column('track_key', sa.String(length=64), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('content', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['author_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['playlist_id'], ['exp_playlists.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('playlist_id', 'author_id', 'client_id', name='uq_exp_playlist_track_request'),
        sa.UniqueConstraint('playlist_id', 'track_key', name='uq_exp_playlist_track')
    )
    op.create_index('ix_exp_playlist_order', 'exp_playlist_tracks', ['playlist_id', 'position', 'id'], unique=False)
    op.create_table('exp_bucket_items',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('match_id', sa.Integer(), nullable=False),
        sa.Column('owner_id', sa.Integer(), nullable=False),
        sa.Column('client_id', sa.String(length=32), nullable=False),
        sa.Column('idea_key', sa.String(length=64), nullable=False),
        sa.Column('digest', sa.String(length=64), nullable=False),
        sa.Column('idea', sa.JSON(), nullable=False),
        sa.Column('game_seq', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['game_seq'], ['games.seq'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['match_id'], ['matches.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('game_seq'),
        sa.UniqueConstraint('match_id', 'idea_key', name='uq_exp_bucket_item'),
        sa.UniqueConstraint('owner_id', 'client_id', name='uq_exp_bucket_request')
    )
    op.create_index(op.f('ix_exp_bucket_items_created_at'), 'exp_bucket_items', ['created_at'], unique=False)
    op.create_index('ix_exp_bucket_match_time', 'exp_bucket_items', ['match_id', 'created_at', 'id'], unique=False)
    op.create_table('exp_music_shares',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('message_id', sa.Integer(), nullable=True),
        sa.Column('campus_message_id', sa.Integer(), nullable=True),
        sa.Column('playlist_id', sa.String(length=32), nullable=True),
        sa.Column('game_seq', sa.Integer(), nullable=True),
        sa.Column('kind', sa.String(length=12), nullable=False),
        sa.Column('content', sa.JSON(none_as_null=True), nullable=True),
        sa.Column('digest', sa.String(length=64), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('track','playlist','aux')", name='ck_exp_music_kind'),
        sa.CheckConstraint('(message_id IS NULL) <> (campus_message_id IS NULL)', name='ck_exp_music_message'),
        sa.ForeignKeyConstraint(['campus_message_id'], ['campus_messages.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['game_seq'], ['games.seq'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['message_id'], ['messages.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['playlist_id'], ['exp_playlists.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('campus_message_id'),
        sa.UniqueConstraint('message_id')
    )
    op.create_index(op.f('ix_exp_music_shares_expires_at'), 'exp_music_shares', ['expires_at'], unique=False)
    op.create_index(op.f('ix_exp_music_shares_game_seq'), 'exp_music_shares', ['game_seq'], unique=False)
    op.create_index(op.f('ix_exp_music_shares_playlist_id'), 'exp_music_shares', ['playlist_id'], unique=False)
    op.create_table('exp_reflections',
        sa.Column('game_seq', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.Column('occurred', sa.Boolean(), nullable=True),
        sa.Column('enjoyed', sa.Boolean(), nullable=True),
        sa.Column('again', sa.Boolean(), nullable=True),
        sa.Column('share_interest', sa.Boolean(), nullable=False),
        sa.Column('note', sa.Text(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['game_seq'], ['games.seq'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('game_seq', 'user_id')
    )
    op.create_index(op.f('ix_exp_reflections_updated_at'), 'exp_reflections', ['updated_at'], unique=False)
    op.create_index(op.f('ix_exp_reflections_user_id'), 'exp_reflections', ['user_id'], unique=False)
    op.create_table('exp_track_reactions',
        sa.Column('track_id', sa.String(length=32), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('value', sa.String(length=12), nullable=False),
        sa.ForeignKeyConstraint(['track_id'], ['exp_playlist_tracks.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('track_id', 'user_id')
    )
    op.create_table('exp_bucket_choices',
        sa.Column('item_id', sa.String(length=32), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('interested', sa.Boolean(), nullable=False),
        sa.Column('saved', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['item_id'], ['exp_bucket_items.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('item_id', 'user_id')
    )
    op.create_table('exp_notices',
        sa.Column('notification_id', sa.Integer(), nullable=False),
        sa.Column('match_id', sa.Integer(), nullable=False),
        sa.Column('playlist_id', sa.String(length=32), nullable=True),
        sa.Column('bucket_id', sa.String(length=32), nullable=True),
        sa.Column('game_seq', sa.Integer(), nullable=True),
        sa.Column('kind', sa.String(length=12), nullable=False),
        sa.ForeignKeyConstraint(['bucket_id'], ['exp_bucket_items.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['game_seq'], ['games.seq'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['match_id'], ['matches.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['notification_id'], ['notifications.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['playlist_id'], ['exp_playlists.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('notification_id')
    )
    op.create_index(op.f('ix_exp_notices_bucket_id'), 'exp_notices', ['bucket_id'], unique=False)
    op.create_index(op.f('ix_exp_notices_game_seq'), 'exp_notices', ['game_seq'], unique=False)
    op.create_index(op.f('ix_exp_notices_match_id'), 'exp_notices', ['match_id'], unique=False)
    op.create_index(op.f('ix_exp_notices_playlist_id'), 'exp_notices', ['playlist_id'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_exp_notices_playlist_id'), table_name='exp_notices')
    op.drop_index(op.f('ix_exp_notices_match_id'), table_name='exp_notices')
    op.drop_index(op.f('ix_exp_notices_game_seq'), table_name='exp_notices')
    op.drop_index(op.f('ix_exp_notices_bucket_id'), table_name='exp_notices')
    op.drop_table('exp_notices')
    op.drop_table('exp_bucket_choices')
    op.drop_table('exp_track_reactions')
    op.drop_index(op.f('ix_exp_reflections_user_id'), table_name='exp_reflections')
    op.drop_index(op.f('ix_exp_reflections_updated_at'), table_name='exp_reflections')
    op.drop_table('exp_reflections')
    op.drop_index(op.f('ix_exp_music_shares_playlist_id'), table_name='exp_music_shares')
    op.drop_index(op.f('ix_exp_music_shares_game_seq'), table_name='exp_music_shares')
    op.drop_index(op.f('ix_exp_music_shares_expires_at'), table_name='exp_music_shares')
    op.drop_table('exp_music_shares')
    op.drop_index('ix_exp_bucket_match_time', table_name='exp_bucket_items')
    op.drop_index(op.f('ix_exp_bucket_items_created_at'), table_name='exp_bucket_items')
    op.drop_table('exp_bucket_items')
    op.drop_index('ix_exp_playlist_order', table_name='exp_playlist_tracks')
    op.drop_table('exp_playlist_tracks')
    op.drop_index(op.f('ix_exp_playlists_updated_at'), table_name='exp_playlists')
    op.drop_index('ix_exp_playlist_match_status', table_name='exp_playlists')
    op.drop_table('exp_playlists')
