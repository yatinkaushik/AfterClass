from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.models import utcnow


class CampusListing(Base):
    __tablename__ = "campus_listings"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    details: Mapped[dict] = mapped_column(JSON)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    paused: Mapped[bool] = mapped_column(Boolean, default=False)


class CampusEvent(Base):
    __tablename__ = "campus_events"
    __table_args__ = (Index("ix_campus_event_directory", "campus_id", "status", "starts_at"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    campus_id: Mapped[int] = mapped_column(ForeignKey("campuses.id", ondelete="CASCADE"))
    submitted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(32))
    venue: Mapped[str] = mapped_column(String(160))
    official_url: Mapped[str | None] = mapped_column(String(500))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16))
    fictional: Mapped[bool] = mapped_column(Boolean, default=False)


class EventInterest(Base):
    __tablename__ = "event_interests"

    event_id: Mapped[str] = mapped_column(ForeignKey("campus_events.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    discoverable: Mapped[bool] = mapped_column(Boolean, default=False)
    intention: Mapped[str] = mapped_column(String(12))


class CampusRequest(Base):
    __tablename__ = "campus_requests"
    __table_args__ = (
        Index("ix_campus_request_pair", "pair_key", "created_at"),
        Index("ix_campus_request_expiry", "status", "expires_at"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    pair_key: Mapped[str] = mapped_column(String(45))
    kind: Mapped[str] = mapped_column(String(16))
    event_id: Mapped[str | None] = mapped_column(ForeignKey("campus_events.id", ondelete="CASCADE"), index=True)
    topic: Mapped[str] = mapped_column(String(100))
    intention: Mapped[str] = mapped_column(String(12))
    intro: Mapped[str] = mapped_column(String(240))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CampusMessage(Base):
    __tablename__ = "campus_messages"
    __table_args__ = (UniqueConstraint("request_id", "sender_id", "client_id", name="uq_campus_message_client"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    request_id: Mapped[str] = mapped_column(ForeignKey("campus_requests.id", ondelete="CASCADE"), index=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    client_id: Mapped[str] = mapped_column(String(36))
    content: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
