from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Notification, User
from app.schemas import NotificationOut
from app.security.deps import get_current_verified_user
from app.security.rate_limit import check_rate_limit
from app.services.notifications import CATEGORIES, PREFERENCES_KEY, preferences
from app.utils.profile_helpers import calculate_age

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationOut])
def list_notifications(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> list[Notification]:
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(40)
        .all()
    )
    result = []
    for row in rows:
        message = row.type == "message" or row.title.casefold().startswith("new message from ")
        result.append(NotificationOut(
            id=row.id, type="message" if message else row.type,
            title="New AfterClass message" if message else row.title,
            body="Open Chats to read it." if message else row.body,
            link=row.link, is_read=row.is_read, created_at=row.created_at,
        ))
    return result


@router.get("/preferences")
def get_preferences(current_user: User = Depends(get_current_verified_user)) -> dict[str, bool]:
    return preferences(_settings_profile(current_user))


def _settings_profile(user: User):
    if not (user.profile and user.profile.onboarding_completed and user.campus.is_active
            and user.age_verified_18_plus and calculate_age(user.birth_date) >= 18):
        raise HTTPException(status_code=403, detail="Complete your verified campus profile first.")
    return user.profile


@router.put("/preferences")
def update_preferences(
    changes: dict[str, bool] = Body(...),
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    if not changes or set(changes) - set(CATEGORIES):
        raise HTTPException(status_code=422, detail="Choose a supported in-app notification category.")
    if db.get_bind().dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    profile = _settings_profile(current_user)
    check_rate_limit(db, f"notification-preferences:{current_user.id}", max_requests=30, commit=False)
    updated = {**preferences(profile), **changes}
    profile.personality_json = {**(profile.personality_json or {}), PREFERENCES_KEY: updated}
    db.commit()
    return updated


@router.post("/read-all")
def mark_all_read(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    db.query(Notification).filter(
        Notification.user_id == current_user.id,
        Notification.is_read == False,  # noqa: E712
    ).update({"is_read": True})
    db.commit()
    return {"ok": True}


@router.post("/{notif_id}/read")
def mark_read(
    notif_id: int,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    notif = (
        db.query(Notification)
        .filter(Notification.id == notif_id, Notification.user_id == current_user.id)
        .first()
    )
    if not notif:
        raise HTTPException(status_code=404, detail="Notification unavailable.")
    notif.is_read = True
    db.commit()
    return {"ok": True}
