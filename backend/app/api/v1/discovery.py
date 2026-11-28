from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.matching.engine import compute_compatibility
from app.models import Match, Profile, Swipe, User
from app.moderation.guardrails import check_text_safety
from app.schemas import DiscoveryCardOut, PhotoItem, PromptItem, SwipeRequest, SwipeResultOut
from app.security.deps import get_current_verified_user
from app.services.notifications import create_and_push_notification
from app.utils.profile_helpers import calculate_age, get_blocked_user_ids
from app.websocket.manager import ws_manager

router = APIRouter(prefix="/discovery", tags=["discovery"])


def _to_card(
    me: Profile,
    target_user: User,
    target_profile: Profile,
    liked_note: str | None = None,
) -> DiscoveryCardOut:
    score, reasons = compute_compatibility(me, target_profile)
    return DiscoveryCardOut(
        user_id=target_user.id,
        handle=target_profile.handle,
        display_name=target_profile.display_name,
        age=calculate_age(target_user.birth_date),
        gender=target_profile.gender,
        department=target_profile.department if target_profile.show_department else None,
        degree_level=target_profile.degree_level,
        graduation_year=target_profile.graduation_year,
        bio=target_profile.bio,
        intent=target_profile.intent,
        prompts=[PromptItem(**p) for p in (target_profile.prompts_json or [])],
        interests=target_profile.interests_json or [],
        photos=[PhotoItem(**ph) for ph in (target_profile.photos_json or [])],
        campus_name=target_user.campus.short_name,
        compatibility_score=score,
        compatibility_reasons=reasons,
        liked_you_note=liked_note,
    )


def _compute_feed(
    db: Session,
    current_user: User,
    intent: str | None = None,
    department: str | None = None,
    graduation_year: int | None = None,
    interest: str | None = None,
    limit: int = 20,
) -> list[DiscoveryCardOut]:
    my_profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not my_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")

    blocked_ids = get_blocked_user_ids(db, current_user.id)
    swiped_ids = {
        s.to_user_id for s in db.query(Swipe).filter(Swipe.from_user_id == current_user.id).all()
    }
    incoming_likes = {
        s.from_user_id: s.note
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
        )
        .all()
    )

    my_prefs = set(my_profile.interested_in_json or ["all"])
    results: list[tuple[bool, int, DiscoveryCardOut]] = []

    for u, p in candidates:
        if u.id in excluded:
            continue
        if calculate_age(u.birth_date) < 18:
            continue

        # Incognito privacy rule: hidden unless they liked current_user
        liked_me = u.id in incoming_likes
        if p.is_incognito and not liked_me:
            continue

        # Mutual preference filtering (if not looking for friends/activity_partner only)
        if intent not in ("friends", "activity_partner"):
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

        card = _to_card(my_profile, u, p, liked_note=incoming_likes.get(u.id))
        results.append((liked_me, card.compatibility_score, card))

    results.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [r[2] for r in results[:limit]]


@router.get("/feed", response_model=list[DiscoveryCardOut])
def get_discovery_feed(
    intent: str | None = Query(default=None),
    department: str | None = Query(default=None),
    graduation_year: int | None = Query(default=None),
    interest: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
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
        limit=limit,
    )


@router.get("/likes-received", response_model=list[DiscoveryCardOut])
def get_likes_received(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> list[DiscoveryCardOut]:
    """Free access to see who liked you — no artificial paywalls."""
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
        if not u or not u.profile:
            continue
        cards.append(_to_card(my_profile, u, u.profile, liked_note=s.note))
    return cards


@router.post("/swipe", response_model=SwipeResultOut)
async def swipe_user(
    payload: SwipeRequest,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> SwipeResultOut:
    if payload.target_user_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot swipe on yourself.")

    blocked_ids = get_blocked_user_ids(db, current_user.id)
    if payload.target_user_id in blocked_ids:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Action unavailable.")

    target_user = db.query(User).filter(User.id == payload.target_user_id, User.is_verified == True).first()  # noqa: E712
    if not target_user or not target_user.profile:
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
    else:
        db.add(
            Swipe(
                from_user_id=current_user.id,
                to_user_id=payload.target_user_id,
                action=payload.action,
                note=payload.note,
            )
        )
    db.commit()

    if payload.action == "pass":
        return SwipeResultOut(matched=False)

    # Check reciprocal like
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
        f"You and {current_user.profile.display_name} matched ({score}% compatible).",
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
    """Undo the most recent 'pass' swipe so the student returns to your deck."""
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

    if not target_user or not target_user.profile or target_user.is_suspended:
        return None
    return _to_card(my_profile, target_user, target_user.profile)


@router.get("/weekly-pick", response_model=DiscoveryCardOut | None)
def get_weekly_pick(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> DiscoveryCardOut | None:
    """Return the highest-compatibility unswiped non-incognito student as Weekly Pick."""
    feed = _compute_feed(db=db, current_user=current_user, limit=1)
    return feed[0] if feed else None
