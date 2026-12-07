from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.campus_hub import cleanup_campus_hub
from app.services.chat import cleanup_chat
from app.services.games import cleanup_games
from app.services.double_dates import purge_double_dates
from app.services.moment_lifecycle import purge_moments
from app.services.experiences import cleanup_experiences
from app.models import Notification, RateLimitEntry, RevokedSession, VerificationToken


def run_retention_cleanup(db: Session, *, now: datetime | None = None) -> dict[str, int]:
    """Purge expired ephemeral security/session/notification records per configured retention."""
    ref = now or datetime.now(timezone.utc)

    vt_cutoff = ref - timedelta(days=max(1, settings.RETENTION_VERIFICATION_DAYS))
    revoked_cutoff = ref - timedelta(days=max(1, settings.RETENTION_REVOKED_SESSION_DAYS))
    rate_cutoff = ref - timedelta(days=max(1, settings.RETENTION_RATE_LIMIT_DAYS))
    notif_cutoff = ref - timedelta(days=max(1, settings.RETENTION_READ_NOTIFICATION_DAYS))

    deleted_tokens = (
        db.query(VerificationToken)
        .filter(VerificationToken.expires_at < vt_cutoff)
        .delete(synchronize_session=False)
    )
    deleted_sessions = (
        db.query(RevokedSession)
        .filter(RevokedSession.revoked_at < revoked_cutoff)
        .delete(synchronize_session=False)
    )
    deleted_rate_limits = (
        db.query(RateLimitEntry)
        .filter(RateLimitEntry.window_start < rate_cutoff)
        .delete(synchronize_session=False)
    )
    deleted_notifications = (
        db.query(Notification)
        .filter(Notification.is_read.is_(True), Notification.created_at < notif_cutoff)
        .delete(synchronize_session=False)
    )
    game_counts = cleanup_games(db, ref)
    double_date_counts, _ = purge_double_dates(db, ref)
    campus_counts = cleanup_campus_hub(db, ref)
    chat_counts = cleanup_chat(db, ref)
    moment_counts, _ = purge_moments(db, ref)
    experience_counts = cleanup_experiences(db, ref)
    db.commit()

    return {
        **campus_counts,
        **chat_counts,
        **game_counts,
        **double_date_counts,
        **moment_counts,
        **experience_counts,
        "verification_tokens": int(deleted_tokens or 0),
        "revoked_sessions": int(deleted_sessions or 0),
        "rate_limit_entries": int(deleted_rate_limits or 0),
        "read_notifications": int(deleted_notifications or 0),
    }
