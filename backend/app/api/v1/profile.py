from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import PhotoVerificationRequest, Profile, User
from app.moderation.guardrails import check_text_safety
from app.schemas import ProfileOut, ProfileUpdate
from app.security.deps import get_current_verified_user
from app.services.media import media_service
from app.utils.profile_helpers import get_blocked_user_ids, serialize_profile

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("/me", response_model=ProfileOut)
def get_my_profile(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")
    return serialize_profile(current_user, profile)


@router.put("/me", response_model=ProfileOut)
def update_my_profile(
    payload: ProfileUpdate,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")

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
        profile.personality_json = payload.personality.model_dump()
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
    if payload.onboarding_completed is not None:
        profile.onboarding_completed = payload.onboarding_completed

    db.commit()
    db.refresh(profile)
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

    raw_bytes = await file.read()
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


@router.get("/by-handle/{handle}", response_model=ProfileOut)
def get_by_handle(
    handle: str,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    clean = handle.strip().lstrip("@").lower()
    profile = db.query(Profile).filter(Profile.handle == clean).first()
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found.")
    blocked = get_blocked_user_ids(db, current_user.id)
    if profile.user_id in blocked or profile.user.is_suspended or not profile.user.is_verified:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found.")
    if profile.is_incognito and profile.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This student is in Incognito mode.")
    return serialize_profile(profile.user, profile)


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
    raw_bytes = await file.read()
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
