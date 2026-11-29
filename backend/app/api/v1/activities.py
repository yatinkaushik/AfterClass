import re
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.v1.matches import _chat_write
from app.core.database import get_db
from app.models import Activity, ActivityParticipant, Notification, Profile, Report, User
from app.moderation.guardrails import check_text_safety
from app.schemas import ActivityCreate, ActivityOut, ActivityParticipantOut, JoinActivityRequest, ReportDetails
from app.security.deps import get_current_verified_user
from app.security.rate_limit import check_rate_limit
from app.services.notifications import add_notification, push_notification
from app.utils.profile_helpers import calculate_age, get_blocked_user_ids

router = APIRouter(prefix="/activities", tags=["activities"])
PRIVATE_DETAILS = re.compile(
    r"https?://|www\.|\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b|(?<!\d)(?:\+?\d[\s().-]*){10,}(?!\d)"
    r"|\b(?:room|flat|apartment|hostel)\s*(?:no\.?\s*|#\s*)?\d+\b",
    re.I,
)


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _eligible(user: User | None, campus_id: int) -> bool:
    return bool(user and user.campus_id == campus_id and user.is_active and user.is_verified
                and not user.is_suspended and user.profile and user.profile.onboarding_completed
                and calculate_age(user.birth_date) >= 18)


def _status(activity: Activity, count: int) -> str:
    if activity.status == "cancelled":
        return "cancelled"
    if activity.status == "completed" or _utc(activity.scheduled_for) <= datetime.now(timezone.utc):
        return "completed"
    return "full" if count >= activity.max_participants else "open"


def _records(db: Session, activity: Activity) -> list[User]:
    return db.query(User).join(ActivityParticipant, ActivityParticipant.user_id == User.id).filter(
        ActivityParticipant.activity_id == activity.id, ActivityParticipant.status == "joined",
    ).order_by(ActivityParticipant.id).all()


def _person(profile: Profile) -> ActivityParticipantOut:
    return ActivityParticipantOut(user_id=profile.user_id, display_name=profile.display_name,
                                  photos=(profile.photos_json or [])[:1])


def _serialize(db: Session, activity: Activity, viewer: User, attendees: list[User] | None = None) -> ActivityOut:
    attendees = _records(db, activity) if attendees is None else attendees
    host = db.get(User, activity.creator_id)
    is_host = viewer.id == activity.creator_id
    is_joined = any(user.id == viewer.id for user in attendees)
    blocked = get_blocked_user_ids(db, viewer.id) | get_blocked_user_ids(db, activity.creator_id)
    roster = [
        _person(user.profile) for user in attendees
        if _eligible(user, activity.campus_id) and user.id not in blocked
        and (not user.profile.is_incognito or user.id in (viewer.id, activity.creator_id))
    ] if is_host or is_joined else []
    return ActivityOut(
        id=activity.id, title=activity.title, description=activity.description, category=activity.category,
        spot=activity.spot, scheduled_for=_utc(activity.scheduled_for), max_participants=activity.max_participants,
        status=_status(activity, len(attendees)), created_at=_utc(activity.created_at), creator=_person(host.profile),
        participants=roster, participant_count=len(attendees), is_host=is_host, is_joined=is_joined,
    )


def _require_viewer(viewer: User) -> None:
    if not _eligible(viewer, viewer.campus_id):
        raise HTTPException(status_code=403, detail="Complete your campus profile to use Hangouts.")


def _activity(db: Session, activity_id: int, viewer: User) -> Activity:
    _require_viewer(viewer)
    activity = db.get(Activity, activity_id)
    if (not activity or activity.campus_id != viewer.campus_id
            or activity.creator_id in get_blocked_user_ids(db, viewer.id)
            or not _eligible(db.get(User, activity.creator_id), viewer.campus_id)):
        raise HTTPException(status_code=404, detail="Hangout not found.")
    return activity


def _validate_text(text: str) -> None:
    safe, error = check_text_safety(text)
    if not safe:
        raise HTTPException(status_code=400, detail=error)
    if PRIVATE_DETAILS.search(text):
        raise HTTPException(status_code=422, detail="Keep contact details and residential addresses out of Hangouts.")


def _validated_fields(payload: ActivityCreate, viewer: User) -> dict:
    title, description = payload.title.strip(), payload.description.strip()
    if len(title) < 4 or len(description) < 8:
        raise HTTPException(status_code=422, detail="Add a title and a description of the plan.")
    for text in (title, description):
        _validate_text(text)
    spot = next((place for place in viewer.campus.spots_json or []
                 if place.casefold() == payload.spot.strip().casefold()), None)
    if not spot:
        raise HTTPException(status_code=422, detail="Choose a listed public campus location.")
    if payload.scheduled_for.utcoffset() is None or _utc(payload.scheduled_for) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=422, detail="Choose a future date and include the time zone.")
    return {"title": title, "description": description, "spot": spot, "category": payload.category,
            "scheduled_for": _utc(payload.scheduled_for), "max_participants": payload.max_participants}


def _require_open(activity: Activity) -> None:
    if _status(activity, 0) in ("cancelled", "completed"):
        raise HTTPException(status_code=409, detail="This hangout is no longer upcoming.")


@router.get("", response_model=list[ActivityOut])
def list_activities(
    category: str | None = Query(default=None, max_length=32),
    spot: str | None = Query(default=None, max_length=100),
    view: Literal["upcoming", "hosted", "joined"] = "upcoming",
    current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db),
) -> list[ActivityOut]:
    _require_viewer(current_user)
    blocked = get_blocked_user_ids(db, current_user.id)
    query = db.query(Activity).filter(Activity.campus_id == current_user.campus_id)
    if view == "upcoming":
        query = query.filter(Activity.status.in_(["open", "full"]), Activity.scheduled_for > datetime.now(timezone.utc))
    elif view == "hosted":
        query = query.filter(Activity.creator_id == current_user.id)
    else:
        query = query.join(ActivityParticipant).filter(Activity.creator_id != current_user.id,
            ActivityParticipant.user_id == current_user.id, ActivityParticipant.status == "joined")
    if category:
        query = query.filter(Activity.category == category)
    if spot:
        query = query.filter(Activity.spot.ilike(f"%{spot}%"))
    return [_serialize(db, event, current_user) for event in query.order_by(Activity.scheduled_for, Activity.id)
            if event.creator_id not in blocked and _eligible(db.get(User, event.creator_id), current_user.campus_id)]


@router.post("", response_model=ActivityOut, status_code=201)
def create_activity(payload: ActivityCreate, current_user: User = Depends(get_current_verified_user),
                    db: Session = Depends(get_db)) -> ActivityOut:
    _chat_write(db)
    _require_viewer(current_user)
    fields = _validated_fields(payload, current_user)
    check_rate_limit(db, f"hangout-create:{current_user.id}", max_requests=10, window_seconds=3600, commit=False)
    activity = Activity(creator_id=current_user.id, campus_id=current_user.campus_id, **fields)
    db.add(activity)
    db.flush()
    db.add(ActivityParticipant(activity_id=activity.id, user_id=current_user.id, status="joined"))
    db.commit()
    return _serialize(db, activity, current_user)


@router.put("/{activity_id}", response_model=ActivityOut)
def update_activity(activity_id: int, payload: ActivityCreate, current_user: User = Depends(get_current_verified_user),
                    db: Session = Depends(get_db)) -> ActivityOut:
    _chat_write(db)
    activity = _activity(db, activity_id, current_user)
    if activity.creator_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the host can edit this hangout.")
    _require_open(activity)
    attendees = _records(db, activity)
    if payload.max_participants < len(attendees):
        raise HTTPException(status_code=422, detail="Capacity cannot be smaller than the current group.")
    for key, value in _validated_fields(payload, current_user).items():
        setattr(activity, key, value)
    activity.status = _status(activity, len(attendees))
    db.commit()
    return _serialize(db, activity, current_user, attendees)


@router.post("/{activity_id}/join", response_model=ActivityOut)
async def join_activity(activity_id: int, payload: JoinActivityRequest, current_user: User = Depends(get_current_verified_user),
                        db: Session = Depends(get_db)) -> ActivityOut:
    _chat_write(db)
    activity = _activity(db, activity_id, current_user)
    _require_open(activity)
    attendees = _records(db, activity)
    participant = db.query(ActivityParticipant).filter_by(activity_id=activity.id, user_id=current_user.id).first()
    if participant and participant.status == "joined":
        return _serialize(db, activity, current_user, attendees)
    if _status(activity, len(attendees)) == "full":
        raise HTTPException(status_code=409, detail="This hangout is full.")
    blocked = get_blocked_user_ids(db, current_user.id)
    if any(user.id in blocked for user in attendees):
        raise HTTPException(status_code=409, detail="This hangout is unavailable to join.")
    if payload.note:
        _validate_text(payload.note)
    first_join = participant is None
    if participant is None:
        participant = ActivityParticipant(activity_id=activity.id, user_id=current_user.id)
        db.add(participant)
    participant.status = "joined"
    participant.note = payload.note.strip() if payload.note else None
    activity.status = _status(activity, len(attendees) + 1)
    notification = None
    if first_join:
        notification = Notification(user_id=activity.creator_id, type="activity", title="Someone joined your hangout",
                                    body="Open Hangouts to see your group.", link="/activities")
        notification = add_notification(db, notification)
    db.commit()
    if notification:
        await push_notification(notification)
    return _serialize(db, activity, current_user)


@router.post("/{activity_id}/leave", response_model=ActivityOut)
def leave_activity(activity_id: int, current_user: User = Depends(get_current_verified_user),
                   db: Session = Depends(get_db)) -> ActivityOut:
    _chat_write(db)
    activity = _activity(db, activity_id, current_user)
    if activity.creator_id == current_user.id:
        raise HTTPException(status_code=403, detail="Hosts can cancel their hangout.")
    _require_open(activity)
    participant = db.query(ActivityParticipant).filter_by(activity_id=activity.id, user_id=current_user.id, status="joined").first()
    if not participant:
        raise HTTPException(status_code=404, detail="Joined hangout not found.")
    participant.status = "left"
    db.flush()
    activity.status = _status(activity, len(_records(db, activity)))
    db.commit()
    return _serialize(db, activity, current_user)


@router.delete("/{activity_id}", status_code=204)
def cancel_activity(activity_id: int, current_user: User = Depends(get_current_verified_user),
                    db: Session = Depends(get_db)) -> None:
    _chat_write(db)
    activity = _activity(db, activity_id, current_user)
    if activity.creator_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the host can cancel this hangout.")
    if activity.status != "cancelled":
        _require_open(activity)
        activity.status = "cancelled"
        db.commit()


@router.post("/{activity_id}/report", status_code=204)
def report_activity(activity_id: int, payload: ReportDetails, current_user: User = Depends(get_current_verified_user),
                    db: Session = Depends(get_db)) -> None:
    _chat_write(db)
    activity = _activity(db, activity_id, current_user)
    if activity.creator_id == current_user.id or len(payload.details.strip()) < 5:
        raise HTTPException(status_code=422, detail="Provide details about another host's hangout.")
    check_rate_limit(db, f"hangout-reports:{current_user.id}", max_requests=5, commit=False)
    db.add(Report(reporter_id=current_user.id, reported_user_id=activity.creator_id, category=payload.category,
                  details=f"Hangout {activity.id}: {payload.details.strip()}"))
    db.commit()
