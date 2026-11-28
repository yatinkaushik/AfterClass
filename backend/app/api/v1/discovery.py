from datetime import date
from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.matching.engine import compute_compatibility
from app.models import Match, Profile, Swipe, User
from app.moderation.guardrails import check_text_safety
from app.schemas import (
    DailyAnswerItem,
    DiscoveryCardOut,
    MusicTaste,
    PhotoItem,
    PromptItem,
    SwipeRequest,
    SwipeResultOut,
)
from app.security.deps import get_current_verified_user
from app.services.notifications import create_and_push_notification
from app.utils.profile_helpers import discovery_age_range, calculate_age, get_blocked_user_ids
from app.websocket.manager import ws_manager

router = APIRouter(prefix="/discovery", tags=["discovery"])

DAILY_QUESTIONS = [
    "What is one tiny campus moment that always improves your day?",
    "If you had a free evening in Chennai with zero deadlines, where would you go?",
    "What song are you currently replaying after class?",
    "What's a green flag you notice within five minutes of meeting someone?",
]

CAMPUS_DATE_IDEAS = [
    {
        "title": "Iced Filter Coffee & Sketchbook Walk",
        "spot": "Java Green -> UB Lawns",
        "vibe": "Casual First Meet",
        "budget": "Free – ₹120",
        "description": "Grab two filter coffees at Java and take a relaxed evening walk past the University Building.",
    },
    {
        "title": "Sunset Badminton Rally",
        "spot": "Tech Park Courts",
        "vibe": "Active & Playful",
        "budget": "Free",
        "description": "Low-pressure 30-minute doubles or singles rally followed by cold lemon soda.",
    },
    {
        "title": "Midnight Maggi & Acoustic Playlist Swap",
        "spot": "Estancia Food Court",
        "vibe": "Late-Night Talk",
        "budget": "₹100 – ₹250",
        "description": "Share one earbud each and trade your top 3 underrated songs over hot Maggi.",
    },
    {
        "title": "Weekend Sunrise Ride to Mahabalipuram",
        "spot": "Potheri Gate -> ECR",
        "vibe": "Weekend Adventure",
        "budget": "₹300 – ₹600",
        "description": "Early morning group or duo ride for coastal coffee and Shore Temple views.",
    },
]


def _to_card(
    me: Profile,
    target_user: User,
    target_profile: Profile,
    liked_note: str | None = None,
    liked_item_type: str | None = None,
    liked_item_ref: str | None = None,
) -> DiscoveryCardOut:
    score, reasons = compute_compatibility(me, target_profile)
    return DiscoveryCardOut(
        user_id=target_user.id,
        handle=target_profile.handle,
        display_name=target_profile.display_name,
        pronouns=target_profile.pronouns,
        age=calculate_age(target_user.birth_date),
        gender=target_profile.gender,
        department=target_profile.department if target_profile.show_department else None,
        degree_level=target_profile.degree_level,
        graduation_year=None if target_profile.hide_graduation_year else target_profile.graduation_year,
        bio=target_profile.bio,
        intent=target_profile.intent,
        prompts=[PromptItem(**p) for p in (target_profile.prompts_json or [])],
        interests=target_profile.interests_json or [],
        music_taste=MusicTaste(**(target_profile.music_taste_json or {})),
        daily_answer=(
            DailyAnswerItem(**target_profile.daily_answer_json)
            if target_profile.daily_answer_json
            else None
        ),
        photos=[PhotoItem(**ph) for ph in (target_profile.photos_json or [])],
        campus_name=target_user.campus.short_name,
        photo_verified=target_profile.photo_verified,
        compatibility_score=score,
        compatibility_reasons=reasons,
        liked_you_note=liked_note,
        liked_item_type=liked_item_type,
        liked_item_ref=liked_item_ref,
    )


def _compute_feed(
    db: Session,
    current_user: User,
    intent: str | None = None,
    department: str | None = None,
    graduation_year: int | None = None,
    interest: str | None = None,
    gender: str | None = None,
    min_age: int | None = None,
    max_age: int | None = None,
    limit: int = 30,
) -> list[DiscoveryCardOut]:
    my_profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not my_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")
    if my_profile.is_paused or not my_profile.onboarding_completed:
        return []

    preferred_min, preferred_max = discovery_age_range(my_profile)
    min_age = min_age if min_age is not None else preferred_min
    max_age = max_age if max_age is not None else preferred_max

    blocked_ids = get_blocked_user_ids(db, current_user.id)
    swiped_ids = {
        s.to_user_id for s in db.query(Swipe).filter(Swipe.from_user_id == current_user.id).all()
    }
    incoming_likes = {
        s.from_user_id: s
        for s in db.query(Swipe)
        .filter(Swipe.to_user_id == current_user.id, Swipe.action.in_(["like", "super_note"]))
        .all()
    }

    excluded = blocked_ids | swiped_ids | {current_user.id}

    candidates = (
        db.query(User, Profile)
        .join(Profile, Profile.user_id == User.id)
        .filter(
            User.campus_id == current_user.campus_id,
            User.is_verified == True,  # noqa: E712
            User.is_active == True,  # noqa: E712
            User.is_suspended == False,  # noqa: E712
            Profile.onboarding_completed == True,  # noqa: E712
            Profile.is_paused == False,  # noqa: E712
        )
        .all()
    )

    my_prefs = set(my_profile.interested_in_json or ["all"])
    results: list[tuple[bool, int, DiscoveryCardOut]] = []

    for u, p in candidates:
        if u.id in excluded:
            continue
        age = calculate_age(u.birth_date)
        if age < 18:
            continue
        if min_age and age < min_age:
            continue
        if max_age and age > max_age:
            continue

        # Department / Year exclusion privacy rules
        if my_profile.exclude_same_department and p.department.lower() == my_profile.department.lower():
            continue
        if my_profile.exclude_same_year and p.graduation_year == my_profile.graduation_year:
            continue
        if p.exclude_same_department and p.department.lower() == my_profile.department.lower():
            continue
        if p.exclude_same_year and p.graduation_year == my_profile.graduation_year:
            continue

        # Incognito privacy rule: hidden unless they liked current_user
        incoming = incoming_likes.get(u.id)
        liked_me = incoming is not None
        if p.is_incognito and not liked_me:
            continue

        # Mutual preference filtering (for romantic/general discovery)
        if intent not in ("friends", "activity_partner"):
            if gender and p.gender != gender:
                continue
            if "all" not in my_prefs and p.gender not in my_prefs and p.gender != "prefer_not_to_say":
                continue
            other_prefs = set(p.interested_in_json or ["all"])
            if "all" not in other_prefs and my_profile.gender not in other_prefs and my_profile.gender != "prefer_not_to_say":
                continue

        if intent and p.intent != intent and p.intent != "open_to_anything":
            continue
        if department and department.lower() not in p.department.lower():
            continue
        if graduation_year and p.graduation_year != graduation_year:
            continue
        if interest:
            p_interests = {i.lower() for i in (p.interests_json or [])}
            if interest.lower() not in p_interests:
                continue

        card = _to_card(
            my_profile,
            u,
            p,
            liked_note=incoming.note if incoming else None,
            liked_item_type=incoming.liked_item_type if incoming else None,
            liked_item_ref=incoming.liked_item_ref if incoming else None,
        )
        results.append((liked_me, card.compatibility_score, card))

    results.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [r[2] for r in results[:limit]]


@router.get("/feed", response_model=list[DiscoveryCardOut])
def get_discovery_feed(
    intent: str | None = Query(default=None),
    department: str | None = Query(default=None),
    graduation_year: int | None = Query(default=None),
    interest: str | None = Query(default=None),
    gender: str | None = Query(default=None),
    min_age: int | None = Query(default=None, ge=18, le=99),
    max_age: int | None = Query(default=None, ge=18, le=99),
    limit: int = Query(default=30, ge=1, le=50),
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> list[DiscoveryCardOut]:
    return _compute_feed(
        db=db,
        current_user=current_user,
        intent=intent,
        department=department,
        graduation_year=graduation_year,
        interest=interest,
        gender=gender,
        min_age=min_age,
        max_age=max_age,
        limit=limit,
    )


@router.get("/likes-received", response_model=list[DiscoveryCardOut])
def get_likes_received(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> list[DiscoveryCardOut]:
    """Free access to see who liked you — zero paywalls or blurred cards."""
    my_profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not my_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")

    blocked_ids = get_blocked_user_ids(db, current_user.id)
    my_swiped_ids = {
        s.to_user_id for s in db.query(Swipe).filter(Swipe.from_user_id == current_user.id).all()
    }
    incoming = (
        db.query(Swipe)
        .filter(Swipe.to_user_id == current_user.id, Swipe.action.in_(["like", "super_note"]))
        .order_by(Swipe.created_at.desc())
        .all()
    )

    cards: list[DiscoveryCardOut] = []
    for s in incoming:
        if s.from_user_id in blocked_ids or s.from_user_id in my_swiped_ids:
            continue
        u = db.query(User).filter(User.id == s.from_user_id, User.is_active == True, User.is_suspended == False).first()  # noqa: E712
        if not u or not u.profile or not u.profile.onboarding_completed:
            continue
        cards.append(
            _to_card(
                my_profile,
                u,
                u.profile,
                liked_note=s.note,
                liked_item_type=s.liked_item_type,
                liked_item_ref=s.liked_item_ref,
            )
        )
    return cards


@router.get("/likes-sent", response_model=list[DiscoveryCardOut])
def get_likes_sent(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> list[DiscoveryCardOut]:
    """View outgoing likes that have not yet matched."""
    my_profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not my_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")

    blocked_ids = get_blocked_user_ids(db, current_user.id)
    outgoing = (
        db.query(Swipe)
        .filter(Swipe.from_user_id == current_user.id, Swipe.action.in_(["like", "super_note"]))
        .order_by(Swipe.created_at.desc())
        .all()
    )

    cards: list[DiscoveryCardOut] = []
    for s in outgoing:
        if s.to_user_id in blocked_ids:
            continue
        u = db.query(User).filter(User.id == s.to_user_id, User.is_active == True, User.is_suspended == False).first()  # noqa: E712
        if not u or not u.profile or not u.profile.onboarding_completed:
            continue
        cards.append(
            _to_card(
                my_profile,
                u,
                u.profile,
                liked_note=s.note,
                liked_item_type=s.liked_item_type,
                liked_item_ref=s.liked_item_ref,
            )
        )
    return cards


@router.post("/swipe", response_model=SwipeResultOut)
async def swipe_user(
    payload: SwipeRequest,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> SwipeResultOut:
    if not current_user.profile or not current_user.profile.onboarding_completed:
        raise HTTPException(status_code=403, detail="Complete onboarding before using Discovery.")
    if payload.target_user_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot swipe on yourself.")

    blocked_ids = get_blocked_user_ids(db, current_user.id)
    if payload.target_user_id in blocked_ids:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Action unavailable.")

    target_user = db.query(User).filter(User.id == payload.target_user_id, User.is_verified == True).first()  # noqa: E712
    if not target_user or not target_user.profile or not target_user.profile.onboarding_completed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")

    if payload.note:
        ok, err = check_text_safety(payload.note)
        if not ok:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)

    existing = (
        db.query(Swipe)
        .filter(Swipe.from_user_id == current_user.id, Swipe.to_user_id == payload.target_user_id)
        .first()
    )
    if existing:
        existing.action = payload.action
        existing.note = payload.note
        existing.liked_item_type = payload.liked_item_type
        existing.liked_item_ref = payload.liked_item_ref
    else:
        db.add(
            Swipe(
                from_user_id=current_user.id,
                to_user_id=payload.target_user_id,
                action=payload.action,
                note=payload.note,
                liked_item_type=payload.liked_item_type,
                liked_item_ref=payload.liked_item_ref,
            )
        )
    db.commit()

    if payload.action == "pass":
        return SwipeResultOut(matched=False)

    reciprocal = (
        db.query(Swipe)
        .filter(
            Swipe.from_user_id == payload.target_user_id,
            Swipe.to_user_id == current_user.id,
            Swipe.action.in_(["like", "super_note"]),
        )
        .first()
    )
    if not reciprocal:
        if payload.action == "super_note":
            await create_and_push_notification(
                db,
                payload.target_user_id,
                "match",
                "Someone sent you a campus note!",
                f"{current_user.profile.display_name} liked your profile with a note.",
                "/likes",
            )
        return SwipeResultOut(matched=False)

    u1, u2 = sorted([current_user.id, payload.target_user_id])
    match = db.query(Match).filter(Match.user1_id == u1, Match.user2_id == u2).first()
    score, _ = compute_compatibility(current_user.profile, target_user.profile)
    if not match:
        match = Match(
            user1_id=u1,
            user2_id=u2,
            origin="swipe",
            compatibility_score=score,
            is_active=True,
        )
        db.add(match)
        try:
            db.commit()
            db.refresh(match)
        except IntegrityError:
            db.rollback()
            match = db.query(Match).filter(Match.user1_id == u1, Match.user2_id == u2).first()

    await create_and_push_notification(
        db,
        payload.target_user_id,
        "match",
        "It's an AfterClass match!",
        f"You and {current_user.profile.display_name} are now matched.",
        f"/chat/{match.id}",
    )
    await ws_manager.send_to_user(
        payload.target_user_id,
        "new_match",
        {"match_id": match.id, "with_user": current_user.profile.display_name, "score": score},
    )

    return SwipeResultOut(matched=True, match_id=match.id, compatibility_score=score)


@router.post("/undo", response_model=DiscoveryCardOut | None)
def undo_last_pass(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> DiscoveryCardOut | None:
    my_profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    last_pass = (
        db.query(Swipe)
        .filter(Swipe.from_user_id == current_user.id, Swipe.action == "pass")
        .order_by(Swipe.created_at.desc(), Swipe.id.desc())
        .first()
    )
    if not last_pass or not my_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No recent pass to undo.")

    target_user = db.query(User).filter(User.id == last_pass.to_user_id).first()
    db.delete(last_pass)
    db.commit()

    if not target_user or not target_user.profile or not target_user.profile.onboarding_completed or target_user.is_suspended:
        return None
    return _to_card(my_profile, target_user, target_user.profile)


@router.get("/weekly-pick", response_model=DiscoveryCardOut | None)
def get_weekly_pick(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> DiscoveryCardOut | None:
    feed = _compute_feed(db=db, current_user=current_user, limit=1)
    return feed[0] if feed else None


@router.get("/daily-question")
def get_daily_question(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    today_str = date.today().isoformat()
    q_idx = date.today().toordinal() % len(DAILY_QUESTIONS)
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    return {
        "date": today_str,
        "question": DAILY_QUESTIONS[q_idx],
        "my_answer": profile.daily_answer_json if profile else None,
    }


@router.post("/daily-question")
def answer_daily_question(
    answer: str = Body(..., embed=True, min_length=2, max_length=240),
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    ok, err = check_text_safety(answer)
    if not ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)

    today_str = date.today().isoformat()
    q_idx = date.today().toordinal() % len(DAILY_QUESTIONS)
    profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    profile.daily_answer_json = {
        "question": DAILY_QUESTIONS[q_idx],
        "answer": answer.strip(),
        "date": today_str,
    }
    db.commit()
    return profile.daily_answer_json


@router.get("/date-ideas")
def get_date_ideas(
    _current_user: User = Depends(get_current_verified_user),
) -> list[dict]:
    return CAMPUS_DATE_IDEAS
