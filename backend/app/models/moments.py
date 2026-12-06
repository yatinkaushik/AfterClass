from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, JSON, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Moment(Base):
    __tablename__ = "moments"
    __table_args__ = (
        UniqueConstraint("author_id", "client_id", name="uq_moment_publish"),
        CheckConstraint("status IN ('active','expired','deleted','restricted')", name="ck_moment_status"),
        CheckConstraint("audience IN ('matches','campus','selected')", name="ck_moment_audience"),
        CheckConstraint("kind IN ('text','photo','poll','music','activity')", name="ck_moment_kind"),
        Index("ix_moments_campus_feed", "campus_id", "status", "created_at", "id"),
        Index("ix_moments_author_expiry", "author_id", "status", "expires_at"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    campus_id: Mapped[int] = mapped_column(ForeignKey("campuses.id", ondelete="CASCADE"))
    client_id: Mapped[str] = mapped_column(String(36))
    digest: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(12))
    category: Mapped[str] = mapped_column(String(24))
    audience: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(12), default="active")
    poll_notified: Mapped[bool] = mapped_column(Boolean, default=False)
    text: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class MomentPreference(Base):
    __tablename__ = "moment_preferences"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    archive: Mapped[bool] = mapped_column(Boolean, default=False)
    poll_updates: Mapped[bool] = mapped_column(Boolean, default=False)


class MomentAudience(Base):
    __tablename__ = "moment_audience"
    __table_args__ = (
        CheckConstraint("(match_id IS NULL) <> (campus_request_id IS NULL)", name="ck_moment_audience_connection"),
    )

    moment_id: Mapped[str] = mapped_column(ForeignKey("moments.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    match_id: Mapped[int | None] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), index=True)
    campus_request_id: Mapped[str | None] = mapped_column(ForeignKey("campus_requests.id", ondelete="CASCADE"), index=True)


class MomentMedia(Base):
    __tablename__ = "moment_media"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    moment_id: Mapped[str | None] = mapped_column(ForeignKey("moments.id", ondelete="CASCADE"), unique=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    image: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    byte_count: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class MomentOption(Base):
    __tablename__ = "moment_options"
    moment_id: Mapped[str] = mapped_column(ForeignKey("moments.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    label: Mapped[str] = mapped_column(String(80))


class MomentVote(Base):
    __tablename__ = "moment_votes"
    __table_args__ = (
        ForeignKeyConstraint(["moment_id", "position"], ["moment_options.moment_id", "moment_options.position"], ondelete="CASCADE"),
    )

    moment_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    position: Mapped[int] = mapped_column(Integer)


class MomentReaction(Base):
    __tablename__ = "moment_reactions"
    moment_id: Mapped[str] = mapped_column(ForeignKey("moments.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    value: Mapped[str | None] = mapped_column(String(16))
    notified: Mapped[bool] = mapped_column(Boolean, default=False)


class MomentViewerState(Base):
    __tablename__ = "moment_viewer_states"
    __table_args__ = (Index("ix_moment_viewer_saved", "user_id", "saved", "moment_id"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    moment_id: Mapped[str] = mapped_column(ForeignKey("moments.id", ondelete="CASCADE"), primary_key=True, index=True)
    seen: Mapped[bool] = mapped_column(Boolean, default=False)
    saved: Mapped[bool] = mapped_column(Boolean, default=False)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)


class MomentMute(Base):
    __tablename__ = "moment_mutes"
    __table_args__ = (CheckConstraint("user_id <> author_id", name="ck_moment_mute_other"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)


class MomentNotice(Base):
    __tablename__ = "moment_notices"
    notification_id: Mapped[int] = mapped_column(ForeignKey("notifications.id", ondelete="CASCADE"), primary_key=True)
    moment_id: Mapped[str] = mapped_column(ForeignKey("moments.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))


class MomentReport(Base):
    __tablename__ = "moment_reports"
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    moment_id: Mapped[str | None] = mapped_column(ForeignKey("moments.id", ondelete="SET NULL"), index=True)
    snapshot: Mapped[dict] = mapped_column(JSON)
    image: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    byte_count: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class MomentReply(Base):
    __tablename__ = "moment_replies"
    __table_args__ = (
        CheckConstraint("(message_id IS NULL) <> (campus_message_id IS NULL)", name="ck_moment_reply_scope"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    message_id: Mapped[int | None] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), unique=True)
    campus_message_id: Mapped[int | None] = mapped_column(ForeignKey("campus_messages.id", ondelete="CASCADE"), unique=True)
    moment_id: Mapped[str | None] = mapped_column(ForeignKey("moments.id", ondelete="SET NULL"), index=True)
