from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SharedPlaylist(Base):
    __tablename__ = "exp_playlists"
    __table_args__ = (
        UniqueConstraint("owner_id", "client_id", name="uq_exp_playlist_request"),
        CheckConstraint("status IN ('active','archived','closed')", name="ck_exp_playlist_status"),
        Index("ix_exp_playlist_match_status", "match_id", "status", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"))
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    client_id: Mapped[str] = mapped_column(String(32))
    digest: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(String(280))
    status: Mapped[str] = mapped_column(String(12), default="active")
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class PlaylistTrack(Base):
    __tablename__ = "exp_playlist_tracks"
    __table_args__ = (
        UniqueConstraint("playlist_id", "track_key", name="uq_exp_playlist_track"),
        UniqueConstraint("playlist_id", "author_id", "client_id", name="uq_exp_playlist_track_request"),
        Index("ix_exp_playlist_order", "playlist_id", "position", "id"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    playlist_id: Mapped[str] = mapped_column(ForeignKey("exp_playlists.id", ondelete="CASCADE"))
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    client_id: Mapped[str] = mapped_column(String(32))
    track_key: Mapped[str] = mapped_column(String(64))
    position: Mapped[int] = mapped_column(Integer)
    content: Mapped[dict] = mapped_column(JSON)


class TrackReaction(Base):
    __tablename__ = "exp_track_reactions"
    track_id: Mapped[str] = mapped_column(ForeignKey("exp_playlist_tracks.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    value: Mapped[str] = mapped_column(String(12))


class MusicShare(Base):
    __tablename__ = "exp_music_shares"
    __table_args__ = (
        CheckConstraint("(message_id IS NULL) <> (campus_message_id IS NULL)", name="ck_exp_music_message"),
        CheckConstraint("kind IN ('track','playlist','aux')", name="ck_exp_music_kind"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    message_id: Mapped[int | None] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), unique=True)
    campus_message_id: Mapped[int | None] = mapped_column(ForeignKey("campus_messages.id", ondelete="CASCADE"), unique=True)
    playlist_id: Mapped[str | None] = mapped_column(ForeignKey("exp_playlists.id", ondelete="SET NULL"), index=True)
    game_seq: Mapped[int | None] = mapped_column(ForeignKey("games.seq", ondelete="SET NULL"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    content: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    digest: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class DateBucketItem(Base):
    __tablename__ = "exp_bucket_items"
    __table_args__ = (
        UniqueConstraint("match_id", "idea_key", name="uq_exp_bucket_item"),
        UniqueConstraint("owner_id", "client_id", name="uq_exp_bucket_request"),
        Index("ix_exp_bucket_match_time", "match_id", "created_at", "id"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"))
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    client_id: Mapped[str] = mapped_column(String(32))
    idea_key: Mapped[str] = mapped_column(String(64))
    digest: Mapped[str] = mapped_column(String(64))
    idea: Mapped[dict] = mapped_column(JSON)
    game_seq: Mapped[int | None] = mapped_column(ForeignKey("games.seq", ondelete="SET NULL"), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class DateBucketChoice(Base):
    __tablename__ = "exp_bucket_choices"
    item_id: Mapped[str] = mapped_column(ForeignKey("exp_bucket_items.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    interested: Mapped[bool] = mapped_column(Boolean, default=False)
    saved: Mapped[bool] = mapped_column(Boolean, default=False)


class DateReflection(Base):
    __tablename__ = "exp_reflections"
    game_seq: Mapped[int] = mapped_column(ForeignKey("games.seq", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    revision: Mapped[int] = mapped_column(Integer)
    occurred: Mapped[bool | None] = mapped_column(Boolean)
    enjoyed: Mapped[bool | None] = mapped_column(Boolean)
    again: Mapped[bool | None] = mapped_column(Boolean)
    share_interest: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class ExperienceNotice(Base):
    __tablename__ = "exp_notices"

    notification_id: Mapped[int] = mapped_column(ForeignKey("notifications.id", ondelete="CASCADE"), primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), index=True)
    playlist_id: Mapped[str | None] = mapped_column(ForeignKey("exp_playlists.id", ondelete="SET NULL"), index=True)
    bucket_id: Mapped[str | None] = mapped_column(ForeignKey("exp_bucket_items.id", ondelete="SET NULL"), index=True)
    game_seq: Mapped[int | None] = mapped_column(ForeignKey("games.seq", ondelete="SET NULL"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
