from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, JSON, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PairInvitation(Base):
    __tablename__ = "dd_invitations"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    recipient_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    digest: Mapped[str | None] = mapped_column(String(64), unique=True)
    open_sender: Mapped[int | None] = mapped_column(Integer, unique=True)
    status: Mapped[str] = mapped_column(String(12))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Pair(Base):
    __tablename__ = "dd_pairs"
    __table_args__ = (
        CheckConstraint("first_id < second_id", name="ck_dd_distinct_pair_members"),
        Index("ix_dd_pair_discovery", "campus_id", "paused", "id"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    campus_id: Mapped[int] = mapped_column(ForeignKey("campuses.id", ondelete="CASCADE"))
    first_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    second_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    paused: Mapped[bool] = mapped_column(Boolean, default=False)
    draft: Mapped[int | None] = mapped_column(Integer)
    published: Mapped[int | None] = mapped_column(Integer)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class PairSeat(Base):
    __tablename__ = "dd_pair_seats"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    pair_id: Mapped[str] = mapped_column(ForeignKey("dd_pairs.id", ondelete="CASCADE"), index=True)


class PairPhoto(Base):
    __tablename__ = "dd_pair_photos"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    pair_id: Mapped[str] = mapped_column(ForeignKey("dd_pairs.id", ondelete="CASCADE"), index=True)
    uploader_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    photo: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    byte_count: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class PairRevision(Base):
    __tablename__ = "dd_pair_revisions"
    pair_id: Mapped[str] = mapped_column(ForeignKey("dd_pairs.id", ondelete="CASCADE"), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    content: Mapped[dict] = mapped_column(JSON)
    photo_id: Mapped[str | None] = mapped_column(ForeignKey("dd_pair_photos.id", ondelete="SET NULL"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PairApproval(Base):
    __tablename__ = "dd_pair_approvals"
    __table_args__ = (ForeignKeyConstraint(["pair_id", "version"], ["dd_pair_revisions.pair_id", "dd_pair_revisions.version"], ondelete="CASCADE"),)
    pair_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)


class PairInterest(Base):
    __tablename__ = "dd_interests"
    __table_args__ = (
        CheckConstraint("sender_pair != target_pair", name="ck_dd_distinct_interest_pairs"),
        Index("ix_dd_interest_target", "target_pair", "status"),
    )
    sender_pair: Mapped[str] = mapped_column(ForeignKey("dd_pairs.id", ondelete="CASCADE"), primary_key=True)
    target_pair: Mapped[str] = mapped_column(ForeignKey("dd_pairs.id", ondelete="CASCADE"), primary_key=True)
    sender_version: Mapped[int] = mapped_column(Integer)
    target_version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class InterestApproval(Base):
    __tablename__ = "dd_interest_approvals"
    __table_args__ = (ForeignKeyConstraint(["sender_pair", "target_pair"], ["dd_interests.sender_pair", "dd_interests.target_pair"], ondelete="CASCADE"),)
    sender_pair: Mapped[str] = mapped_column(String(32), primary_key=True)
    target_pair: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)


class PairBookmark(Base):
    __tablename__ = "dd_bookmarks"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    pair_id: Mapped[str] = mapped_column(ForeignKey("dd_pairs.id", ondelete="CASCADE"), primary_key=True, index=True)
    action: Mapped[str] = mapped_column(String(8))


class Group(Base):
    __tablename__ = "dd_groups"
    __table_args__ = (
        CheckConstraint("first_pair < second_pair", name="ck_dd_distinct_group_pairs"),
        CheckConstraint("status IN ('pending','active','closed')", name="ck_dd_group_status"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    live_key: Mapped[str | None] = mapped_column(String(65), unique=True)
    first_pair: Mapped[str] = mapped_column(ForeignKey("dd_pairs.id", ondelete="CASCADE"), index=True)
    second_pair: Mapped[str] = mapped_column(ForeignKey("dd_pairs.id", ondelete="CASCADE"), index=True)
    first_version: Mapped[int] = mapped_column(Integer)
    second_version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class GroupMember(Base):
    __tablename__ = "dd_group_members"
    group_id: Mapped[str] = mapped_column(ForeignKey("dd_groups.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    muted: Mapped[bool] = mapped_column(Boolean, default=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    read_through: Mapped[int] = mapped_column(Integer, default=0)


class GroupMessage(Base):
    __tablename__ = "dd_messages"
    __table_args__ = (
        UniqueConstraint("group_id", "sender_id", "client_id", name="uq_dd_message_send"),
        Index("ix_dd_message_history", "group_id", "id"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[str] = mapped_column(ForeignKey("dd_groups.id", ondelete="CASCADE"))
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    content: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(8))
    client_id: Mapped[str] = mapped_column(String(36))
    digest: Mapped[str] = mapped_column(String(64))
    reply_to_id: Mapped[int | None] = mapped_column(ForeignKey("dd_messages.id", ondelete="SET NULL"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class GroupVoice(Base):
    __tablename__ = "dd_voice"
    message_id: Mapped[int] = mapped_column(ForeignKey("dd_messages.id", ondelete="CASCADE"), primary_key=True)
    uploader_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    audio: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    byte_count: Mapped[int] = mapped_column(Integer)
    duration_ms: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class GroupReaction(Base):
    __tablename__ = "dd_reactions"
    message_id: Mapped[int] = mapped_column(ForeignKey("dd_messages.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    emoji: Mapped[str] = mapped_column(String(12))


class GroupHide(Base):
    __tablename__ = "dd_message_hides"
    message_id: Mapped[int] = mapped_column(ForeignKey("dd_messages.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)


class GroupVibe(Base):
    __tablename__ = "dd_vibes"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    group_id: Mapped[str] = mapped_column(ForeignKey("dd_groups.id", ondelete="CASCADE"), index=True)
    live_key: Mapped[str | None] = mapped_column(String(32), unique=True)
    questions: Mapped[list] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(12))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class VibeAnswer(Base):
    __tablename__ = "dd_vibe_answers"
    vibe_id: Mapped[str] = mapped_column(ForeignKey("dd_vibes.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    choices: Mapped[list] = mapped_column(JSON)


class DatePlan(Base):
    __tablename__ = "dd_plans"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    group_id: Mapped[str] = mapped_column(ForeignKey("dd_groups.id", ondelete="CASCADE"), index=True)
    live_key: Mapped[str | None] = mapped_column(String(32), unique=True)
    version: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(12))
    saved: Mapped[bool] = mapped_column(Boolean, default=False)
    shared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class PlanPreference(Base):
    __tablename__ = "dd_plan_preferences"
    plan_id: Mapped[str] = mapped_column(ForeignKey("dd_plans.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    choices: Mapped[dict] = mapped_column(JSON)


class PlanRevision(Base):
    __tablename__ = "dd_plan_revisions"
    plan_id: Mapped[str] = mapped_column(ForeignKey("dd_plans.id", ondelete="CASCADE"), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    proposal: Mapped[dict] = mapped_column(JSON)


class PlanApproval(Base):
    __tablename__ = "dd_plan_approvals"
    __table_args__ = (ForeignKeyConstraint(["plan_id", "version"], ["dd_plan_revisions.plan_id", "dd_plan_revisions.version"], ondelete="CASCADE"),)
    plan_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)


class DoubleDateNotice(Base):
    __tablename__ = "dd_notices"
    __table_args__ = (UniqueConstraint("user_id", "dedupe", name="uq_dd_notice"),)
    notification_id: Mapped[int] = mapped_column(ForeignKey("notifications.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    group_id: Mapped[str | None] = mapped_column(ForeignKey("dd_groups.id", ondelete="CASCADE"), index=True)
    pair_id: Mapped[str | None] = mapped_column(ForeignKey("dd_pairs.id", ondelete="CASCADE"), index=True)
    invitation_id: Mapped[str | None] = mapped_column(ForeignKey("dd_invitations.id", ondelete="CASCADE"), index=True)
    message_id: Mapped[int | None] = mapped_column(ForeignKey("dd_messages.id", ondelete="CASCADE"), index=True)
    dedupe: Mapped[str] = mapped_column(String(100))


class DoubleDateMediaReport(Base):
    __tablename__ = "dd_media_reports"
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    message_id: Mapped[int | None] = mapped_column(ForeignKey("dd_messages.id", ondelete="SET NULL"), index=True)
    photo_id: Mapped[str | None] = mapped_column(ForeignKey("dd_pair_photos.id", ondelete="SET NULL"), index=True)
