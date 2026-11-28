from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Activity, ActivityParticipant, Profile, User
from app.moderation.guardrails import check_text_safety
from app.schemas import ActivityCreate, ActivityOut, ActivityParticipantOut, JoinActivityRequest, PhotoItem
from app.security.deps import get_current_verified_user
from app.services.notifications import create_and_push_notification
from app.utils.profile_helpers import get_blocked_user_ids, serialize_preview

router = APIRouter(prefix="/activities", tags=["activities"])


def _serialize_activity(db: Session, activity: Activity, current_user_id: int) -> ActivityOut:
    creator_profile = db.query(Profile).filter(Profile.user_id == activity.creator_id).first()
    participants_rows = (
        db.query(ActivityParticipant, Profile)
        .join(Profile, Profile.user_id == ActivityParticipant.user_id)
        .filter(ActivityParticipant.activity_id == activity.id, ActivityParticipant.status == "joined")
        .all()
    )
    participants = [
        ActivityParticipantOut(
            user_id=p.user_id,
            handle=p.handle,
            display_name=p.display_name,
            photos=[PhotoItem(**ph) for ph in (p.photos_json or [])],
            note=ap.note,
        )
        for ap, p in participants_rows
    ]
    is_joined = any(pt.user_id == current_user_id for pt in participants)
    return ActivityOut(
        id=activity.id,
        title=activity.title,
        description=activity.description,
        category=activity.category,
        spot=activity.spot,
        scheduled_for=activity.scheduled_for,
        max_participants=activity.max_participants,
        status=activity.status,
        created_at=activity.created_at,
        creator=serialize_preview(creator_profile),
        participants=participants,
        is_joined=is_joined,
    )


@router.get("", response_model=list[ActivityOut])
def list_activities(
    category: str | None = Query(default=None),
    spot: str | None = Query(default=None),
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> list[ActivityOut]:
    blocked_ids = get_blocked_user_ids(db, current_user.id)
    query = db.query(Activity).filter(
        Activity.campus_id == current_user.campus_id,
        Activity.status.in_(["open", "full"]),
    )
    if category:
        query = query.filter(Activity.category == category)
    if spot:
        query = query.filter(Activity.spot.ilike(f"%{spot}%"))

    rows = query.order_by(Activity.scheduled_for.asc()).all()
    return [_serialize_activity(db, a, current_user.id) for a in rows if a.creator_id not in blocked_ids]


@router.post("", response_model=ActivityOut, status_code=status.HTTP_201_CREATED)
def create_activity(
    payload: ActivityCreate,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> ActivityOut:
    for txt in (payload.title, payload.description, payload.spot):
        ok, err = check_text_safety(txt)
        if not ok:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)

    activity = Activity(
        creator_id=current_user.id,
        campus_id=current_user.campus_id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        category=payload.category,
        spot=payload.spot.strip(),
        scheduled_for=payload.scheduled_for,
        max_participants=payload.max_participants,
        status="open",
    )
    db.add(activity)
    db.flush()

    db.add(ActivityParticipant(activity_id=activity.id, user_id=current_user.id, status="joined"))
    db.commit()
    db.refresh(activity)
    return _serialize_activity(db, activity, current_user.id)


@router.post("/{activity_id}/join", response_model=ActivityOut)
async def join_activity(
    activity_id: int,
    payload: JoinActivityRequest,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> ActivityOut:
    activity = db.query(Activity).filter(Activity.id == activity_id).first()
    if not activity or activity.campus_id != current_user.campus_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activity not found.")
    if activity.status in ("cancelled", "completed"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Activity is no longer open.")

    blocked = get_blocked_user_ids(db, current_user.id)
    if activity.creator_id in blocked:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot join this activity.")

    existing = (
        db.query(ActivityParticipant)
        .filter(ActivityParticipant.activity_id == activity_id, ActivityParticipant.user_id == current_user.id)
        .first()
    )
    if existing and existing.status == "joined":
        return _serialize_activity(db, activity, current_user.id)

    joined_count = (
        db.query(ActivityParticipant)
        .filter(ActivityParticipant.activity_id == activity_id, ActivityParticipant.status == "joined")
        .count()
    )
    if joined_count >= activity.max_participants:
        activity.status = "full"
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This hangout is already full.")

    if existing:
        existing.status = "joined"
        existing.note = payload.note
    else:
        db.add(
            ActivityParticipant(
                activity_id=activity_id,
                user_id=current_user.id,
                status="joined",
                note=payload.note,
            )
        )

    if joined_count + 1 >= activity.max_participants:
        activity.status = "full"

    db.commit()
    db.refresh(activity)

    if activity.creator_id != current_user.id:
        await create_and_push_notification(
            db,
            activity.creator_id,
            "activity",
            "Someone joined your campus hangout!",
            f"{current_user.profile.display_name} joined \"{activity.title}\" at {activity.spot}.",
            "/activities",
        )

    return _serialize_activity(db, activity, current_user.id)


@router.post("/{activity_id}/leave", response_model=ActivityOut)
def leave_activity(
    activity_id: int,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> ActivityOut:
    activity = db.query(Activity).filter(Activity.id == activity_id).first()
    if not activity:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activity not found.")
    if activity.creator_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Creators cannot leave; cancel the hangout instead.")

    part = (
        db.query(ActivityParticipant)
        .filter(ActivityParticipant.activity_id == activity_id, ActivityParticipant.user_id == current_user.id)
        .first()
    )
    if part:
        part.status = "left"
        if activity.status == "full":
            activity.status = "open"
        db.commit()
        db.refresh(activity)
    return _serialize_activity(db, activity, current_user.id)


@router.delete("/{activity_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel_activity(
    activity_id: int,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> None:
    activity = db.query(Activity).filter(Activity.id == activity_id).first()
    if not activity:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activity not found.")
    if activity.creator_id != current_user.id and not current_user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the creator can cancel this hangout.")
    activity.status = "cancelled"
    db.commit()
