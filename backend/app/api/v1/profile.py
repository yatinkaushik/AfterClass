import logging
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile, status
from sqlalchemy import and_
from sqlalchemy.orm import Session

from app.api.v1.blind_match import end_blind_activity, notify_blind_change
from app.api.v1.matches import _chat_write
from app.api.v1.discovery import _available_profile, _to_card
from app.core.config import settings
from app.matching.preferences import DiscoveryPreferences
from app.core.database import get_db
from app.services.features import availability, require
from app.models import PhotoVerificationRequest, Profile, Swipe, User
from app.models.games import Game
from app.models.models import ProfileVoice
from app.moderation.guardrails import check_text_safety
from app.schemas import DiscoveryCardOut, OnboardingOut, OnboardingUpdate, PhotoOrder, ProfileOut, ProfileUpdate
from app.schemas.schemas import PhotoStory, PollDraft
from app.services.profile_voice import MAX_VOICE_BYTES, voice_duration_ms
from app.security.deps import authenticate_access_token, bearer_scheme, get_current_verified_user
from app.security.rate_limit import check_rate_limit
from app.services.campus_hub import close_connections, export_campus_data
from app.services.chat import export_chat, utcnow
from app.services.games import end_games, export_games, game_participant, game_peers, revoke_game_notices
from app.services.experiences import account_notices, export_experiences, match_peers, signal_experiences
from app.services.double_dates import (
    account_exit, export_double_dates, hide_account, invalidate_pair_reviews, signals as double_date_signals,
)
from app.services.media import MAX_UPLOAD_BYTES, media_service
from app.services.moment_lifecycle import author_targets, discard_account_notices, export_moments, signals as moment_signals
from app.utils.profile_helpers import (
    DISCOVERY_MAX_AGE, DISCOVERY_MIN_AGE, ONBOARDING_STEP,
    calculate_age, discovery_age_range, get_blocked_user_ids, serialize_profile,
)
from app.websocket.manager import ws_manager

router = APIRouter(prefix="/profile", tags=["profile"])
VERIFICATION_POSE = "Hold up two fingers beside your chin in a clear, well-lit photo."
logger = logging.getLogger(__name__)


def remove_photo(photo_id: str, *, evidence: bool = False) -> None:
    try:
        media_service.delete_photo(photo_id, evidence=evidence)
    except OSError:
        logger.warning("Could not remove a photo file after updating its access record.")


def _cover_changed(db: Session, profile: Profile) -> list[str]:
    profile.photo_verified = False
    pending = db.query(PhotoVerificationRequest).filter_by(user_id=profile.user_id, status="pending").all()
    for request in pending:
        request.status = "rejected"
        request.reviewer_notes = "Your cover photo changed. Submit a new photo when you are ready."
        request.reviewed_at = datetime.now(timezone.utc)
    return [request.image_id for request in pending]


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


PHOTO_PROMPTS = ("The story behind this", "My favourite campus corner", "A rare sighting",
                 "A day worth repeating", "My happy place", "Ask me about this")


def safe_profile_text(value: str) -> str:
    clean = value.strip()
    if clean:
        ok, detail = check_text_safety(clean)
        if not ok:
            raise HTTPException(400, detail)
    return clean


@router.get("/photo-prompts")
def photo_prompts() -> tuple[str, ...]:
    return PHOTO_PROMPTS


def apply_profile_update(profile: Profile, payload: ProfileUpdate) -> None:
    if payload.bio is not None:
        ok, err = check_text_safety(payload.bio)
        if not ok:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)
        profile.bio = payload.bio.strip()

    if payload.display_name is not None:
        if len(payload.display_name.strip()) < 2:
            raise HTTPException(status_code=400, detail="Enter a display name with at least two characters.")
        profile.display_name = payload.display_name.strip()
    if payload.pronouns is not None:
        profile.pronouns = payload.pronouns.strip() or None
    if payload.gender is not None:
        profile.gender = payload.gender
    if payload.interested_in is not None:
        if not payload.interested_in or not set(payload.interested_in) <= {"all", "woman", "man", "non_binary"}:
            raise HTTPException(status_code=400, detail="Choose who you want to meet.")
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
        for prompt in payload.prompts:
            safe_profile_text(prompt.question)
            safe_profile_text(prompt.answer)
        profile.prompts_json = [p.model_dump() for p in payload.prompts[:4]]
    if payload.interests is not None:
        profile.interests_json = [i.strip() for i in payload.interests if i.strip()][:12]
    if payload.music_taste is not None:
        profile.music_taste_json = {**(profile.music_taste_json or {}), **payload.music_taste.model_dump(exclude_unset=True)}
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
    _chat_write(db)
    if payload.blind_match_opt_in:
        require(availability(db, current_user.campus_id), "blind_match")
    profile = own_profile(db, current_user)
    if payload.onboarding_completed is not None and payload.onboarding_completed != profile.onboarding_completed:
        raise HTTPException(status_code=400, detail="Complete your profile through onboarding.")
    now = utcnow()
    moment_people = author_targets(db, current_user.id, now)
    apply_profile_update(profile, payload)
    if payload.min_age is not None or payload.max_age is not None:
        previous_min, previous_max = discovery_age_range(profile)
        minimum = payload.min_age if payload.min_age is not None else previous_min
        maximum = payload.max_age if payload.max_age is not None else previous_max
        if minimum > maximum:
            raise HTTPException(status_code=400, detail="Maximum age must be at least the minimum age.")
        profile.personality_json = {
            **(profile.personality_json or {}), DISCOVERY_MIN_AGE: minimum, DISCOVERY_MAX_AGE: maximum,
        }
    game_partners = []
    double_date_people = set()
    if payload.is_paused is True or payload.is_incognito is True:
        now = datetime.now(timezone.utc)
        game_partners = game_peers(db, current_user.id)
        close_connections(db, current_user.id, now=now)
        end_games(db, and_(Game.campus_request_id.is_not(None), game_participant(current_user.id)), now)
        double_date_people = hide_account(db, current_user.id, now)
    affected = end_blind_activity(db, current_user.id) if leave_blind else []
    db.flush()
    moment_people |= author_targets(db, current_user.id, now)
    music_visibility_changed = any(getattr(payload, field) is not None for field in ("music_taste", "is_paused", "is_incognito"))
    music_people = match_peers(db, current_user.id) | {current_user.id} if music_visibility_changed else set()
    db.commit()
    await notify_blind_change(*affected)
    await ws_manager.revoke_game_views(game_partners)
    await double_date_signals(double_date_people, revoke=True)
    await moment_signals(moment_people, revoke=True)
    await signal_experiences(music_people, revoke=True)
    return serialize_profile(current_user, profile)


def serialize_onboarding(user: User, profile: Profile) -> OnboardingOut:
    return OnboardingOut(
        **serialize_profile(user, profile).model_dump(),
        birth_date=user.birth_date,
        step=(profile.personality_json or {}).get(ONBOARDING_STEP, 1),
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
            profile.completed_at = datetime.now(timezone.utc)
        else:
            metadata[ONBOARDING_STEP] = max(reached, payload.step + 1)
    profile.personality_json = metadata
    db.commit()
    return serialize_onboarding(current_user, profile)


@router.put("/discovery-preferences", response_model=ProfileOut)
async def update_discovery_preferences(payload: DiscoveryPreferences, user: User = Depends(get_current_verified_user),
                                 db: Session = Depends(get_db)) -> ProfileOut:
    for entries in (payload.attributes, payload.matching):
        for entry in entries.values():
            for value in entry.values:
                safe_profile_text(value)
    _chat_write(db)
    profile = own_profile(db, user)
    revised = payload.model_dump()
    now = utcnow()
    moment_people = author_targets(db, user.id, now) if revised != profile.discovery_json else set()
    changed = invalidate_pair_reviews(db, user.id, utcnow()) if revised != profile.discovery_json else set()
    profile.discovery_json = revised
    db.flush()
    if moment_people:
        moment_people |= author_targets(db, user.id, now)
    db.commit()
    await double_date_signals(changed, revoke=True)
    await moment_signals(moment_people, revoke=True)
    return serialize_profile(user, profile)


@router.put("/photos/order", response_model=ProfileOut)
def reorder_photos(
    payload: PhotoOrder,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    _chat_write(db)
    profile = own_profile(db, current_user)
    photos = {photo["id"]: photo for photo in (profile.photos_json or [])}
    if len(payload.photo_ids) != len(photos) or set(payload.photo_ids) != set(photos):
        raise HTTPException(status_code=409, detail="Photo list changed. Refresh and try again.")
    cover_changed = bool(photos and payload.photo_ids[0] != next(iter(photos)))
    profile.photos_json = [photos[photo_id] for photo_id in payload.photo_ids]
    obsolete = _cover_changed(db, profile) if cover_changed else []
    db.commit()
    for image_id in obsolete:
        remove_photo(image_id, evidence=True)
    return serialize_profile(current_user, profile)


@router.post("/photos", response_model=ProfileOut)
async def upload_photo(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    return await _save_photo(file, current_user, db)


@router.put("/photos/{photo_id}", response_model=ProfileOut)
async def replace_photo(
    photo_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    return await _save_photo(file, current_user, db, replacing=photo_id)


def _limit_upload(db: Session, user_id: int, *, evidence: bool = False) -> None:
    _chat_write(db)
    check_rate_limit(db, f"{'verification' if evidence else 'photo'}-upload:{user_id}",
                     max_requests=5 if evidence else 20, window_seconds=3600)


async def _save_photo(file: UploadFile, user: User, db: Session, replacing: str | None = None) -> ProfileOut:
    _limit_upload(db, user.id)
    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    _chat_write(db)
    profile = own_profile(db, user)
    photos = list(profile.photos_json or [])
    position = next((i for i, photo in enumerate(photos) if photo["id"] == replacing), None)
    if replacing and position is None:
        raise HTTPException(status_code=404, detail="Photo not found.")
    if not replacing and len(photos) >= 6:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Maximum 6 profile photos allowed.")

    photo_meta = media_service.save_profile_photo(user.id, raw_bytes)
    if position is None:
        photos.append(photo_meta)
    else:
        photos[position] = photo_meta
    profile.photos_json = photos
    obsolete = _cover_changed(db, profile) if position == 0 or len(photos) == 1 else []
    try:
        db.commit()
    except Exception:
        db.rollback()
        remove_photo(photo_meta["id"])
        raise
    if replacing:
        remove_photo(replacing)
    for image_id in obsolete:
        remove_photo(image_id, evidence=True)
    return serialize_profile(user, profile)


@router.delete("/photos/{photo_id}", response_model=ProfileOut)
def delete_photo(
    photo_id: str,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    _chat_write(db)
    profile = own_profile(db, current_user)

    photos = list(profile.photos_json or [])
    new_photos = [p for p in photos if p.get("id") != photo_id]
    if len(new_photos) == len(photos):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found.")

    profile.photos_json = new_photos
    obsolete = _cover_changed(db, profile) if photos[0]["id"] == photo_id else []
    db.commit()
    remove_photo(photo_id)
    for image_id in obsolete:
        remove_photo(image_id, evidence=True)
    return serialize_profile(current_user, profile)


@router.put("/photos/{photo_id}/story", response_model=ProfileOut)
def save_photo_story(photo_id: str, payload: PhotoStory,
                     user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)) -> ProfileOut:
    _chat_write(db)
    profile = own_profile(db, user)
    if payload.prompt and payload.prompt not in PHOTO_PROMPTS:
        raise HTTPException(422, "Choose a photo prompt from the catalogue.")
    photos = profile.photos_json or []
    if not any(photo["id"] == photo_id for photo in photos):
        raise HTTPException(404, "Photo not found.")
    caption = safe_profile_text(payload.caption)
    profile.photos_json = [
        {**photo, "caption": caption, "prompt": payload.prompt or None} if photo["id"] == photo_id else photo
        for photo in photos
    ]
    db.commit()
    return serialize_profile(user, profile)


@router.put("/poll", response_model=ProfileOut)
def save_poll(payload: PollDraft, user: User = Depends(get_current_verified_user),
              db: Session = Depends(get_db)) -> ProfileOut:
    question = safe_profile_text(payload.question)
    answers = [safe_profile_text(answer) for answer in payload.answers if len(answer) <= 100]
    if len(question) < 3 or len(answers) != 3 or not all(answers) or len({a.casefold() for a in answers}) != 3:
        raise HTTPException(422, "Enter a question and three different answers of up to 100 characters.")
    _chat_write(db)
    profile = own_profile(db, user)
    previous = profile.poll_json or {}
    if previous.get("question") != question or previous.get("answers") != answers:
        profile.poll_json = {"id": uuid4().hex, "question": question, "answers": answers}
    db.commit()
    return serialize_profile(user, profile)


@router.delete("/poll", response_model=ProfileOut)
def delete_poll(user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)) -> ProfileOut:
    _chat_write(db)
    profile = own_profile(db, user)
    profile.poll_json = None
    db.commit()
    return serialize_profile(user, profile)


@router.put("/voice", response_model=ProfileOut)
async def save_voice(request: Request, user: User = Depends(get_current_verified_user),
                     credentials=Depends(bearer_scheme), db: Session = Depends(get_db)) -> ProfileOut:
    _chat_write(db)
    check_rate_limit(db, f"profile-voice-upload:{user.id}",
                     max_requests=max(1, settings.PROFILE_VOICE_UPLOADS_PER_HOUR), window_seconds=3600)
    if request.headers.get("content-type") != "audio/wav":
        raise HTTPException(415, "Upload a WAV recording.")
    limit = min(MAX_VOICE_BYTES, settings.PROFILE_VOICE_MAX_BYTES)
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > limit:
            raise HTTPException(413, "Recording exceeds your profile voice storage quota.")
        data.extend(chunk)
    audio = bytes(data)
    duration = voice_duration_ms(audio, limit)

    _chat_write(db)
    db.expire_all()
    user = authenticate_access_token(credentials.credentials, db)
    profile = own_profile(db, user)
    if not (user.is_active and user.is_verified and not user.is_suspended and user.campus.is_active
            and user.age_verified_18_plus and calculate_age(user.birth_date) >= 18 and profile.onboarding_completed):
        raise HTTPException(403, "Complete onboarding to publish a voice prompt.")
    voice = db.get(ProfileVoice, user.id)
    if voice is None:
        voice = ProfileVoice(user_id=user.id)
        db.add(voice)
    voice.id = uuid4().hex
    voice.audio = audio
    voice.duration_ms = duration
    db.commit()
    return serialize_profile(user, profile)


@router.delete("/voice", response_model=ProfileOut)
def delete_voice(user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)) -> ProfileOut:
    _chat_write(db)
    profile = own_profile(db, user)
    voice = db.get(ProfileVoice, user.id)
    if voice:
        db.delete(voice)
    db.commit()
    return serialize_profile(user, profile)


@router.get("/card/{user_id}", response_model=DiscoveryCardOut)
def get_card(
    user_id: int,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> DiscoveryCardOut:
    profile = db.query(Profile).filter(Profile.user_id == user_id).first() if 0 < user_id < 2**63 else None
    if not profile or not current_user.profile or (
        profile.user_id != current_user.id
        and not _available_profile(current_user, profile.user, get_blocked_user_ids(db, current_user.id), False)
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found.")
    return _to_card(current_user.profile, profile.user, profile, flags=availability(db, current_user.campus_id))


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_my_account(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> None:
    _chat_write(db)
    user_id = current_user.id
    profile = current_user.profile
    photo_ids = [photo["id"] for photo in profile.photos_json or []] if profile else []
    evidence_ids = db.scalars(db.query(PhotoVerificationRequest.image_id).filter_by(user_id=user_id).statement).all()
    affected = end_blind_activity(db, user_id)
    game_partners = game_peers(db, user_id)
    moment_people = author_targets(db, user_id, utcnow())
    experience_people = match_peers(db, user_id)
    account_notices(db, user_id)
    discard_account_notices(db, user_id)
    revoke_game_notices(db, user_id)
    double_date_people = account_exit(db, user_id, utcnow(), deleting=True)
    db.flush()
    db.delete(current_user)
    db.commit()
    for photo_id in photo_ids:
        remove_photo(photo_id)
    for image_id in evidence_ids:
        remove_photo(image_id, evidence=True)
    await ws_manager.close_invalid(user_id)
    await double_date_signals(double_date_people - {user_id}, revoke=True)
    await moment_signals((moment_people | set(game_partners)) - {user_id}, revoke=True)
    await signal_experiences(experience_people, revoke=True)
    await ws_manager.revoke_game_views(game_partners)
    await notify_blind_change(*affected)


@router.get("/export")
def export_my_data(
    response: Response,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    """Export personal profile data as JSON for user transparency."""
    response.headers["Cache-Control"] = "no-store"
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    return {
        "email": current_user.email,
        "email_verified_at": current_user.email_verified_at,
        "created_at": current_user.created_at.isoformat(),
        "campus": current_user.campus.name,
        "profile": serialize_profile(current_user, profile).model_dump() if profile else None,
        "campus_hub": export_campus_data(db, current_user.id),
        "chat": export_chat(db, current_user),
        "games": export_games(db, current_user, utcnow()),
        "experiences": export_experiences(db, current_user, utcnow()),
        "double_dates": export_double_dates(db, current_user.id),
        "moments": export_moments(db, current_user, utcnow()),
        "sent_poll_interactions": [
            {"target_user_id": swipe.to_user_id, "response": swipe.poll_context_json, "note": swipe.note}
            for swipe in db.query(Swipe).filter_by(from_user_id=current_user.id, liked_item_type="poll")
        ],
    }


@router.get("/export/chat")
def export_chat_page(response: Response, before_id: int | None = Query(default=None, gt=0, le=2**63 - 1),
                     current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    return export_chat(db, current_user, before_id)


@router.get("/export/games")
def export_games_page(response: Response, before: int | None = Query(default=None, gt=0, le=2**63 - 1),
                      current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    return export_games(db, current_user, utcnow(), before)


def _latest_verification(db: Session, user_id: int) -> PhotoVerificationRequest | None:
    return db.query(PhotoVerificationRequest).filter_by(user_id=user_id).order_by(
        PhotoVerificationRequest.id.desc(),
    ).first()


@router.get("/photo-verification")
def photo_verification_status(
    response: Response,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    response.headers["Cache-Control"] = "no-store"
    profile = own_profile(db, current_user)
    latest = _latest_verification(db, current_user.id)
    if latest and latest.status == "approved" and not profile.photo_verified:
        latest = None
    return {
        "status": latest.status if latest else ("approved" if profile.photo_verified else "not_submitted"),
        "pose_prompt": VERIFICATION_POSE,
        "reviewer_notes": latest.reviewer_notes if latest else None,
        "image_url": latest.image_url if latest and latest.status == "pending" else None,
    }


@router.post("/photo-verification", status_code=status.HTTP_201_CREATED)
async def submit_photo_verification(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    """Submit a local manual photo verification pose for moderator review."""
    _limit_upload(db, current_user.id, evidence=True)
    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    _chat_write(db)
    profile = own_profile(db, current_user)
    if not (profile.onboarding_completed and profile.photos_json and current_user.campus.is_active
            and current_user.age_verified_18_plus and calculate_age(current_user.birth_date) >= 18):
        raise HTTPException(status_code=403, detail="Complete your profile and add a profile photo first.")
    if profile.photo_verified or db.query(PhotoVerificationRequest.id).filter_by(
        user_id=current_user.id, status="pending",
    ).first():
        raise HTTPException(status_code=409, detail="Your photo check is already pending or approved.")
    saved = media_service.save_profile_photo(current_user.id, raw_bytes, evidence=True)
    req = PhotoVerificationRequest(
        user_id=current_user.id,
        pose_prompt=VERIFICATION_POSE,
        image_id=saved["id"],
        image_url=saved["url"],
        status="pending",
    )
    db.add(req)
    try:
        db.commit()
    except Exception:
        db.rollback()
        remove_photo(saved["id"], evidence=True)
        raise
    db.refresh(req)
    return {"id": req.id, "status": req.status, "message": "Submitted for local moderator review."}
