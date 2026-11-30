from datetime import date
from sqlalchemy import or_
from sqlalchemy.orm import Session, object_session

from app.matching.preferences import public_attributes
from app.models import Block, Profile, User
from app.models.models import ProfileVoice
from app.schemas import (
    CampusOut,
    DailyAnswerItem,
    MatchUserPreview,
    MusicTaste,
    PersonalityTraits,
    PhotoItem,
    ProfileOut,
    PromptItem,
    VoicePrompt,
)


def calculate_age(birth_date: date) -> int:
    today = date.today()
    return today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))


def get_blocked_user_ids(db: Session, user_id: int) -> set[int]:
    rows = (
        db.query(Block)
        .filter(or_(Block.blocker_id == user_id, Block.blocked_id == user_id))
        .all()
    )
    blocked: set[int] = set()
    for row in rows:
        if row.blocker_id != user_id:
            blocked.add(row.blocker_id)
        if row.blocked_id != user_id:
            blocked.add(row.blocked_id)
    return blocked


# Keep private onboarding metadata in the existing extensible profile JSON.
# PersonalityTraits only exposes the five public trait fields.
ONBOARDING_STEP = "_onboarding_step"
DISCOVERY_MIN_AGE = "_discovery_min_age"
DISCOVERY_MAX_AGE = "_discovery_max_age"


def discovery_age_range(profile: Profile) -> tuple[int, int]:
    settings = profile.personality_json or {}
    return settings.get(DISCOVERY_MIN_AGE, 18), settings.get(DISCOVERY_MAX_AGE, 99)


def voice_prompt(user: User) -> VoicePrompt | None:
    db = object_session(user)
    voice = db.get(ProfileVoice, user.id) if db is not None else None
    return VoicePrompt(id=voice.id, url=f"/uploads/voice/{voice.id}", duration_ms=voice.duration_ms) if voice else None


def serialize_profile(user: User, profile: Profile) -> ProfileOut:
    min_age, max_age = discovery_age_range(profile)
    return ProfileOut(
        user_id=user.id,
        discovery_preferences=profile.discovery_json or {},
        poll=profile.poll_json,
        voice=voice_prompt(user),
        handle=profile.handle,
        display_name=profile.display_name,
        pronouns=profile.pronouns,
        gender=profile.gender,
        interested_in=profile.interested_in_json or ["all"],
        department=profile.department,
        degree_level=profile.degree_level,
        graduation_year=profile.graduation_year,
        bio=profile.bio,
        intent=profile.intent,
        prompts=[PromptItem(**p) for p in (profile.prompts_json or [])],
        interests=profile.interests_json or [],
        music_taste=MusicTaste(**(profile.music_taste_json or {})),
        daily_answer=DailyAnswerItem(**profile.daily_answer_json) if profile.daily_answer_json else None,
        personality=PersonalityTraits(**(profile.personality_json or {})),
        photos=[PhotoItem(**ph) for ph in (profile.photos_json or [])],
        is_incognito=profile.is_incognito,
        is_paused=profile.is_paused,
        show_department=profile.show_department,
        hide_graduation_year=profile.hide_graduation_year,
        exclude_same_department=profile.exclude_same_department,
        exclude_same_year=profile.exclude_same_year,
        show_online_status=profile.show_online_status,
        show_read_receipts=profile.show_read_receipts,
        secret_crush_opt_in=profile.secret_crush_opt_in,
        blind_match_opt_in=profile.blind_match_opt_in,
        min_age=min_age,
        max_age=max_age,
        onboarding_completed=profile.onboarding_completed,
        photo_verified=profile.photo_verified,
        campus=CampusOut.model_validate(user.campus),
        age=calculate_age(user.birth_date),
        is_verified=user.is_verified,
        is_admin=user.is_admin,
    )


def serialize_preview(profile: Profile) -> MatchUserPreview:
    return MatchUserPreview(
        user_id=profile.user_id,
        handle=profile.handle,
        display_name=profile.display_name,
        department=profile.department if profile.show_department else None,
        graduation_year=None if profile.hide_graduation_year else profile.graduation_year,
        intent=next(iter(public_attributes(profile).get("intent", [])), ""),
        photos=[PhotoItem(**ph) for ph in (profile.photos_json or [])],
    )
