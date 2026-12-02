from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Game(Base):
    __tablename__ = "games"
    __table_args__ = (
        CheckConstraint("(match_id IS NULL) <> (campus_request_id IS NULL)", name="ck_games_conversation"),
        CheckConstraint("inviter_id <> invitee_id", name="ck_games_players"),
        CheckConstraint("status IN ('pending','accepted','active','ready','completed','declined','withdrawn',"
                        "'cancelled','expired')", name="ck_games_status"),
        UniqueConstraint("inviter_id", "client_id", name="uq_games_invitation"),
        Index("ix_games_match_page", "match_id", "seq"),
        Index("ix_games_campus_page", "campus_request_id", "seq"),
        Index("ix_games_inviter_active", "inviter_id", "expires_at"),
        Index("ix_games_invitee_active", "invitee_id", "expires_at"),
        Index("ix_games_expiration", "status", "expires_at"),
    )

    seq: Mapped[int] = mapped_column(Integer, primary_key=True)
    id: Mapped[str] = mapped_column(String(32), unique=True)
    client_id: Mapped[str] = mapped_column(String(32))
    # Only live games have a key, enforcing one invitation or game per kind and conversation.
    live_key: Mapped[str | None] = mapped_column(String(64), unique=True)
    match_id: Mapped[int | None] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"))
    campus_request_id: Mapped[str | None] = mapped_column(ForeignKey("campus_requests.id", ondelete="CASCADE"))
    inviter_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    invitee_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(12))
    version: Mapped[int] = mapped_column(Integer, default=1)
    round_no: Mapped[int] = mapped_column(Integer, default=1)
    round_count: Mapped[int] = mapped_column(Integer)
    phase: Mapped[str] = mapped_column(String(12), default="answer")
    content: Mapped[dict] = mapped_column(JSON)
    plan: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    shared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class GameSubmission(Base):
    __tablename__ = "game_submissions"

    game_seq: Mapped[int] = mapped_column(ForeignKey("games.seq", ondelete="CASCADE"), primary_key=True)
    round_no: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    step: Mapped[str] = mapped_column(String(12), primary_key=True)
    body: Mapped[dict] = mapped_column(JSON)


class GameOperation(Base):
    __tablename__ = "game_operations"

    game_seq: Mapped[int] = mapped_column(ForeignKey("games.seq", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    client_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    digest: Mapped[str] = mapped_column(String(64))


class HiddenGame(Base):
    __tablename__ = "hidden_games"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    game_seq: Mapped[int] = mapped_column(ForeignKey("games.seq", ondelete="CASCADE"), primary_key=True, index=True)


class GameNotice(Base):
    __tablename__ = "game_notices"

    notification_id: Mapped[int] = mapped_column(ForeignKey("notifications.id", ondelete="CASCADE"), primary_key=True)
    game_seq: Mapped[int] = mapped_column(ForeignKey("games.seq", ondelete="CASCADE"), index=True)


class MutedCampusGames(Base):
    __tablename__ = "muted_campus_games"

    request_id: Mapped[str] = mapped_column(ForeignKey("campus_requests.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
