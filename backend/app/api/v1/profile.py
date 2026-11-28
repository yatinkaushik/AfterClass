from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.v1.blind_match import end_blind_activity, notify_blind_change
from app.api.v1.matches import _chat_write
from app.api.v1.discovery import _available_profile, _to_card
from app.core.database import get_db
from app.models import PhotoVerificationRequest, Profile, User
from app.moderation.guardrails import check_text_safety
from app.schemas import DiscoveryCardOut, OnboardingOut, OnboardingUpdate, PhotoOrder, ProfileOut, ProfileUpdate
from app.security.deps import get_current_verified_user
from app.services.media import MAX_UPLOAD_BYTES, media_service
from app.utils.profile_helpers import (
    DISCOVERY_MAX_AGE, DISCOVERY_MIN_AGE, ONBOARDING_STEP,
    calculate_age, discovery_age_range, get_blocked_user_ids, serialize_profile,
)

router = APIRouter(prefix="/profile", tags=["profile"])


def own_profile(db: Session, user: User) -> Profile:
    profile = db.query(Profile).filter(Profile.user_id == user.id).first()
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")
    return profile


@router.get("/me", response_model=ProfileOut)
def get_my_profile(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    return serialize_profile(current_user, own_profile(db, current_user))


def apply_profile_update(profile: Profile, payload: ProfileUpdate) -> None:
    if payload.bio is not None:
        ok, err = check_text_safety(payload.bio)
        if not ok:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)
        profile.bio = payload.bio.strip()

    if payload.display_name is not None:
        profile.display_name = payload.display_name.strip()
    if payload.pronouns is not None:
        profile.pronouns = payload.pronouns.strip() or None
    if payload.gender is not None:
        profile.gender = payload.gender
    if payload.interested_in is not None:
        profile.interested_in_json = payload.interested_in
    if payload.department is not None:
        profile.department = payload.department.strip()
    if payload.degree_level is not None:
        profile.degree_level = payload.degree_level.strip()
    if payload.graduation_year is not None:
        profile.graduation_year = payload.graduation_year
    if payload.intent is not None:
        profile.intent = payload.intent
    if payload.prompts is not None:
        for p in payload.prompts:
            ok, err = check_text_safety(p.answer)
            if not ok:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)
        profile.prompts_json = [p.model_dump() for p in payload.prompts[:4]]
    if payload.interests is not None:
        profile.interests_json = [i.strip() for i in payload.interests if i.strip()][:12]
    if payload.music_taste is not None:
        profile.music_taste_json = payload.music_taste.model_dump()
    if payload.personality is not None:
        profile.personality_json = {**(profile.personality_json or {}), **payload.personality.model_dump()}
    if payload.is_incognito is not None:
        profile.is_incognito = payload.is_incognito
    if payload.is_paused is not None:
        profile.is_paused = payload.is_paused
    if payload.show_department is not None:
        profile.show_department = payload.show_department
    if payload.hide_graduation_year is not None:
        profile.hide_graduation_year = payload.hide_graduation_year
    if payload.exclude_same_department is not None:
        profile.exclude_same_department = payload.exclude_same_department
    if payload.exclude_same_year is not None:
        profile.exclude_same_year = payload.exclude_same_year
    if payload.show_online_status is not None:
        profile.show_online_status = payload.show_online_status
    if payload.show_read_receipts is not None:
        profile.show_read_receipts = payload.show_read_receipts
    if payload.secret_crush_opt_in is not None:
        profile.secret_crush_opt_in = payload.secret_crush_opt_in
    if payload.blind_match_opt_in is not None:
        profile.blind_match_opt_in = payload.blind_match_opt_in


@router.put("/me", response_model=ProfileOut)
async def update_my_profile(
    payload: ProfileUpdate,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    leave_blind = payload.blind_match_opt_in is False or payload.is_paused is True or payload.is_incognito is True
    if leave_blind:
        _chat_write(db)
    profile = own_profile(db, current_user)
    if payload.onboarding_completed is not None and payload.onboarding_completed != profile.onboarding_completed:
        raise HTTPException(status_code=400, detail="Complete your profile through onboarding.")
    apply_profile_update(profile, payload)
    affected = end_blind_activity(db, current_user.id) if leave_blind else []
    db.commit()
    await notify_blind_change(*affected)
    return serialize_profile(current_user, profile)


def serialize_onboarding(user: User, profile: Profile) -> OnboardingOut:
    min_age, max_age = discovery_age_range(profile)
    return OnboardingOut(
        **serialize_profile(user, profile).model_dump(),
        birth_date=user.birth_date,
        step=(profile.personality_json or {}).get(ONBOARDING_STEP, 1),
        min_age=min_age,
        max_age=max_age,
    )


@router.get("/onboarding", response_model=OnboardingOut)
def get_onboarding(
    response: Response,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> OnboardingOut:
    response.headers["Cache-Control"] = "no-store"
    return serialize_onboarding(current_user, own_profile(db, current_user))


ONBOARDING_FIELDS = {
    1: set(),
    2: {"display_name", "pronouns", "gender", "department", "graduation_year"},
    3: {"interested_in", "intent"},
    4: set(),
    5: {"bio", "prompts", "interests", "music_taste"},
    6: {"is_incognito", "is_paused", "show_department", "hide_graduation_year", "secret_crush_opt_in"},
    7: set(),
}


@router.put("/onboarding", response_model=OnboardingOut)
def save_onboarding(
    payload: OnboardingUpdate,
    response: Response,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> OnboardingOut:
    response.headers["Cache-Control"] = "no-store"
    profile = own_profile(db, current_user)
    if profile.onboarding_completed:
        return serialize_onboarding(current_user, profile)

    metadata = dict(profile.personality_json or {})
    reached = metadata.get(ONBOARDING_STEP, 1)
    if payload.step > reached:
        raise HTTPException(status_code=409, detail="Complete the earlier steps first.")
    if not current_user.age_verified_18_plus or calculate_age(current_user.birth_date) < 18:
        raise HTTPException(status_code=403, detail="AfterClass is for students aged 18 and above.")

    if payload.step == 1 and payload.advance and not payload.adult_acknowledged:
        raise HTTPException(status_code=400, detail="Confirm that you are 18 or older.")
    if payload.step in (2, 7) and payload.advance:
        name = payload.display_name if payload.step == 2 and payload.display_name is not None else profile.display_name
        department = payload.department if payload.step == 2 and payload.department is not None else profile.department
        if len(name.strip()) < 2 or len(department.strip()) < 2:
            raise HTTPException(status_code=400, detail="Enter your display name and department.")
    if payload.step == 3:
        if payload.interested_in is not None and (
            not payload.interested_in or not set(payload.interested_in) <= {"all", "woman", "man", "non_binary"}
        ):
            raise HTTPException(status_code=400, detail="Choose who you want to meet.")
        previous_min, previous_max = discovery_age_range(profile)
        minimum = payload.min_age if payload.min_age is not None else previous_min
        maximum = payload.max_age if payload.max_age is not None else previous_max
        if minimum > maximum:
            raise HTTPException(status_code=400, detail="Maximum age must be at least the minimum age.")
        metadata.update({DISCOVERY_MIN_AGE: minimum, DISCOVERY_MAX_AGE: maximum})

    fields = payload.model_dump(include=ONBOARDING_FIELDS[payload.step], exclude_none=True)
    apply_profile_update(profile, ProfileUpdate.model_validate(fields))
    if payload.advance:
        if payload.step == 7:
            profile.onboarding_completed = True
        else:
            metadata[ONBOARDING_STEP] = max(reached, payload.step + 1)
    profile.personality_json = metadata
    db.commit()
    return serialize_onboarding(current_user, profile)


@router.put("/photos/order", response_model=ProfileOut)
def reorder_photos(
    payload: PhotoOrder,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    profile = own_profile(db, current_user)
    photos = {photo["id"]: photo for photo in (profile.photos_json or [])}
    if len(payload.photo_ids) != len(photos) or set(payload.photo_ids) != set(photos):
        raise HTTPException(status_code=409, detail="Photo list changed. Refresh and try again.")
    profile.photos_json = [photos[photo_id] for photo_id in payload.photo_ids]
    db.commit()
    return serialize_profile(current_user, profile)


@router.post("/photos", response_model=ProfileOut)
async def upload_photo(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")

    photos = list(profile.photos_json or [])
    if len(photos) >= 6:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Maximum 6 profile photos allowed.")

    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    photo_meta = media_service.save_profile_photo(current_user.id, raw_bytes)
    photos.append(photo_meta)
    profile.photos_json = photos
    db.commit()
    db.refresh(profile)
    return serialize_profile(current_user, profile)


@router.delete("/photos/{photo_id}", response_model=ProfileOut)
def delete_photo(
    photo_id: str,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")

    photos = list(profile.photos_json or [])
    new_photos = [p for p in photos if p.get("id") != photo_id]
    if len(new_photos) == len(photos):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found.")

    media_service.delete_photo(photo_id)
    profile.photos_json = new_photos
    db.commit()
    db.refresh(profile)
    return serialize_profile(current_user, profile)


@router.get("/by-handle/{handle}", response_model=DiscoveryCardOut)
def get_by_handle(
    handle: str,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> DiscoveryCardOut:
    clean = handle.strip().lstrip("@").lower()
    profile = db.query(Profile).filter(Profile.handle == clean).first()
    if not profile or not current_user.profile or (
        profile.user_id != current_user.id
        and not _available_profile(current_user, profile.user, get_blocked_user_ids(db, current_user.id), False)
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found.")
    return _to_card(current_user.profile, profile.user, profile)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_account(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> None:
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if profile:
        for ph in (profile.photos_json or []):
            if ph.get("id"):
                media_service.delete_photo(ph["id"])
    db.delete(current_user)
    db.commit()


@router.get("/export")
def export_my_data(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    """Export personal profile data as JSON for user transparency."""
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    return {
        "email": current_user.email,
        "created_at": current_user.created_at.isoformat(),
        "campus": current_user.campus.name,
        "profile": serialize_profile(current_user, profile).model_dump() if profile else None,
    }


@router.post("/photo-verification", status_code=status.HTTP_201_CREATED)
async def submit_photo_verification(
    pose_prompt: str = Form("Hold up two fingers near your chin"),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    """Submit a local manual photo verification pose for moderator review."""
    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    saved = media_service.save_profile_photo(current_user.id, raw_bytes)
    req = PhotoVerificationRequest(
        user_id=current_user.id,
        pose_prompt=pose_prompt,
        image_id=saved["id"],
        image_url=saved["url"],
        status="pending",
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    return {"id": req.id, "status": req.status, "message": "Submitted for local moderator review."}
