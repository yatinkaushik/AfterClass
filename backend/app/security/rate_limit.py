from datetime import datetime, timedelta, timezone
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import RateLimitEntry


def check_rate_limit(
    db: Session,
    key: str,
    max_requests: int = 30,
    window_seconds: int = 60,
    *, commit: bool = True,
) -> None:
    """Local database-backed fixed-window rate limiter."""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=window_seconds)

    entry = db.query(RateLimitEntry).filter(RateLimitEntry.key == key).first()
    if entry is None:
        entry = RateLimitEntry(key=key, window_start=now, count=1)
        db.add(entry)
        if commit:
            db.commit()
        return

    window_start = entry.window_start
    if window_start.tzinfo is None:
        window_start = window_start.replace(tzinfo=timezone.utc)

    if window_start < cutoff:
        entry.window_start = now
        entry.count = 1
        if commit:
            db.commit()
        return

    if entry.count >= max_requests:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please slow down and try again shortly.",
        )

    entry.count += 1
    if commit:
        db.commit()
