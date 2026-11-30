from app.services.notifications import add_notification
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.matching.engine import compute_compatibility
from app.matching.preferences import allows_dealbreakers
from app.models import Match, Notification, Profile, SecretCrush, User
from app.schemas import SecretCrushCreate, SecretCrushOut, SecretCrushPreview
from app.security.deps import get_current_verified_user
from app.security.rate_limit import check_rate_limit
from app.utils.profile_helpers import calculate_age, get_blocked_user_ids
from app.websocket.manager import ws_manager

router = APIRouter(prefix="/secret-crush", tags=["secret-crush"])
MAX_CRUSHES = 5
MUTATION_LIMIT = 24


def eligible(user: User, profile: Profile) -> bool:
    return (
        user.is_active and user.is_verified and not user.is_suspended
        and user.age_verified_18_plus and calculate_age(user.birth_date) >= 18
        and profile.onboarding_completed and profile.secret_crush_opt_in
        and not profile.is_paused and not profile.is_incognito
    )


def serialize_crush(
    crush: SecretCrush, profile: Profile | None = None, match: Match | None = None,
    *, new_reveal: bool = False,
) -> SecretCrushOut:
    revealed = profile is not None and match is not None
    preview = SecretCrushPreview(
        handle=profile.handle, display_name=profile.display_name,
        photo_url=profile.photos_json[0]["thumb_url"] if profile.photos_json else None,
    ) if revealed else None
    return SecretCrushOut(
        id=crush.id,
        target_handle=crush.target_handle,
        is_revealed=revealed,
        revealed_at=crush.revealed_at if revealed else None,
        created_at=crush.created_at,
        matched_user=preview,
        match_id=match.id if revealed else None,
        new_reveal=new_reveal,
    )


def start_crush_write(db: Session, user_id: int) -> None:
    # SQLite serializes writers so slot allocation and mutual creation are atomic.
    if db.get_bind().dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    check_rate_limit(db, f"secret-crush:{user_id}", max_requests=MUTATION_LIMIT)
    if db.get_bind().dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")


@router.get("", response_model=list[SecretCrushOut])
def list_secret_crushes(
    response: Response,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> list[SecretCrushOut]:
    response.headers["Cache-Control"] = "no-store"
    crushes = (
        db.query(SecretCrush)
        .filter(SecretCrush.user_id == current_user.id)
        .order_by(SecretCrush.created_at, SecretCrush.id)
        .all()
    )
    my_profile = current_user.profile
    if not my_profile or not eligible(current_user, my_profile):
        return [serialize_crush(crush) for crush in crushes]

    blocked = get_blocked_user_ids(db, current_user.id)
    revealed_ids = {
        crush.target_user_id for crush in crushes
        if crush.is_revealed and crush.target_user_id and crush.target_user_id not in blocked
    }
    if not revealed_ids:
        return [serialize_crush(crush) for crush in crushes]

    profiles = {
        user.id: profile
        for user, profile in db.query(User, Profile).join(Profile).filter(
            User.id.in_(revealed_ids), User.campus_id == current_user.campus_id,
        )
        if eligible(user, profile)
    }
    matches = {
        (match.user2_id if match.user1_id == current_user.id else match.user1_id): match
        for match in db.query(Match).filter(
            Match.is_active.is_(True),
            or_(
                (Match.user1_id == current_user.id) & Match.user2_id.in_(revealed_ids),
                (Match.user2_id == current_user.id) & Match.user1_id.in_(revealed_ids),
            ),
        )
    }
    return [
        serialize_crush(crush, profiles.get(crush.target_user_id), matches.get(crush.target_user_id))
        if crush.is_revealed else serialize_crush(crush)
        for crush in crushes
    ]


@router.post("", response_model=SecretCrushOut, status_code=status.HTTP_201_CREATED)
async def add_secret_crush(
    payload: SecretCrushCreate,
    response: Response,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> SecretCrushOut:
    response.headers["Cache-Control"] = "no-store"
    user_id = current_user.id
    start_crush_write(db, user_id)
    my_profile = current_user.profile
    if not my_profile or not my_profile.onboarding_completed:
        raise HTTPException(status_code=403, detail="Complete onboarding before using Secret Crush.")
    if not current_user.age_verified_18_plus or calculate_age(current_user.birth_date) < 18:
        raise HTTPException(status_code=403, detail="Secret Crush is for students aged 18 and above.")
    if not my_profile.secret_crush_opt_in:
        raise HTTPException(status_code=403, detail="Enable Secret Crush in your Profile settings first.")
    if payload.target_handle == my_profile.handle:
        raise HTTPException(status_code=400, detail="You cannot add your own handle.")

    entries = db.query(SecretCrush.target_handle).filter(SecretCrush.user_id == user_id).all()
    if any(handle == payload.target_handle for (handle,) in entries):
        raise HTTPException(status_code=409, detail="That handle is already in your private list.")
    if len(entries) >= MAX_CRUSHES:
        raise HTTPException(status_code=400, detail="All five slots are full. Remove an entry first.")

    crush = SecretCrush(user_id=user_id, target_handle=payload.target_handle)
    db.add(crush)
    db.flush()

    match = target_profile = None
    new_reveal = False
    if eligible(current_user, my_profile):
        blocked = get_blocked_user_ids(db, user_id)
        # Look up reciprocity directly. An unmatched entry never records a target account ID.
        candidate = (
            db.query(User, Profile, SecretCrush)
            .join(Profile, Profile.user_id == User.id)
            .join(SecretCrush, SecretCrush.user_id == User.id)
            .filter(
                Profile.handle == payload.target_handle,
                User.campus_id == current_user.campus_id,
                User.id.not_in(blocked),
                User.is_active.is_(True),
                User.is_verified.is_(True),
                User.is_suspended.is_(False),
                User.age_verified_18_plus.is_(True),
                Profile.onboarding_completed.is_(True),
                Profile.secret_crush_opt_in.is_(True),
                Profile.is_incognito.is_(False),
                Profile.is_paused.is_(False),
                SecretCrush.target_handle == my_profile.handle,
                SecretCrush.created_at >= current_user.created_at,
                or_(SecretCrush.is_revealed.is_(False), SecretCrush.target_user_id == user_id),
            )
            .first()
        )
        if candidate:
            target, other_profile, reciprocal = candidate
            if eligible(target, other_profile) and allows_dealbreakers(my_profile, other_profile):
                first, second = sorted((user_id, target.id))
                match = db.query(Match).filter_by(user1_id=first, user2_id=second).first()
                if not match:
                    score, _ = compute_compatibility(my_profile, other_profile)
                    match = Match(user1_id=first, user2_id=second, origin="secret_crush", compatibility_score=score)
                    db.add(match)
                    db.flush()
                if match.is_active:
                    target_profile = other_profile
                    now = datetime.now(timezone.utc)
                    new_reveal = not (crush.is_revealed or reciprocal.is_revealed)
                    crush.is_revealed = reciprocal.is_revealed = True
                    crush.target_user_id = target.id
                    reciprocal.target_user_id = user_id
                    crush.revealed_at = now
                    reciprocal.revealed_at = reciprocal.revealed_at or now
                    link = f"/chat/{match.id}"
                    if new_reveal and not db.query(Notification.id).filter_by(type="secret_crush", link=link).first():
                        notification = Notification(
                            user_id=target.id, type="secret_crush", title="A Secret Crush is mutual",
                            body="You both added each other. Your conversation is ready in Chats.", link=link,
                        )
                        add_notification(db, notification)

    db.commit()
    result = serialize_crush(crush, target_profile, match, new_reveal=new_reveal)
    if target_profile:
        # Invalidate live data for the other participant, without broadcasting a reveal toast.
        await ws_manager.send_to_user(target_profile.user_id, "secret_crush_reveal", {})
    return result


@router.delete("/{crush_id:int}", status_code=status.HTTP_204_NO_CONTENT)
def remove_secret_crush(
    crush_id: int,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> None:
    user_id = current_user.id
    start_crush_write(db, user_id)
    crush = db.query(SecretCrush).filter_by(id=crush_id, user_id=user_id).first()
    if not crush:
        raise HTTPException(status_code=404, detail="Secret Crush entry not found.")
    db.delete(crush)
    db.commit()
