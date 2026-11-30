from datetime import date, datetime, timedelta, timezone
from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.matching.engine import compute_compatibility, music_categories, shared_music_taste
from app.models import Match, Notification, Profile, Swipe, User, WeeklyPick
from app.moderation.guardrails import check_text_safety
from app.schemas import (
    DiscoveryCardOut,
    LikeCardOut,
    MusicTaste,
    PhotoItem,
    PromptItem,
    SwipeRequest,
    SwipeResultOut,
    WeeklyPickOut,
)
from app.security.deps import get_current_verified_user
from app.services.notifications import add_notification, push_notification
from app.services.campus_engagement import CAMPUS_TIME, campus_ideas, daily_window, shared_answer
from app.security.rate_limit import check_rate_limit
from app.utils.profile_helpers import discovery_age_range, calculate_age, get_blocked_user_ids, voice_prompt
from app.websocket.manager import ws_manager

router = APIRouter(prefix="/discovery", tags=["discovery"])

def _to_card(
    me: Profile,
    target_user: User,
    target_profile: Profile,
    liked_note: str | None = None,
    liked_item_type: str | None = None,
    liked_item_ref: str | None = None,
    poll_context: dict[str, str] | None = None,
) -> DiscoveryCardOut:
    score, reasons = compute_compatibility(me, target_profile)
    return DiscoveryCardOut(
        user_id=target_user.id,
        poll=target_profile.poll_json,
        voice=voice_prompt(target_user),
        poll_context=poll_context,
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
        daily_answer=shared_answer(target_profile),
        photos=[PhotoItem(**ph) for ph in (target_profile.photos_json or [])],
        campus_name=target_user.campus.short_name,
        photo_verified=target_profile.photo_verified,
        compatibility_score=score,
        compatibility_reasons=reasons,
        shared_interests=sorted({i.strip().casefold() for i in me.interests_json or [] if i.strip()}
                                & {i.strip().casefold() for i in target_profile.interests_json or [] if i.strip()}),
        shared_music=list(dict.fromkeys(item for _, item in shared_music_taste(me, target_profile))),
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
    music: str | None = None,
    gender: str | None = None,
    min_age: int | None = None,
    max_age: int | None = None,
    limit: int | None = 30,
    weekly: bool = False,
    only_user_id: int | None = None,
    excluded_ids: set[int] | None = None,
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

    excluded = blocked_ids | swiped_ids | {current_user.id} | (excluded_ids or set())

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
    )
    if only_user_id is not None:
        candidates = candidates.filter(User.id == only_user_id)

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
        if weekly:
            other_min, other_max = discovery_age_range(p)
            if not other_min <= calculate_age(current_user.birth_date) <= other_max:
                continue
            if my_profile.intent != p.intent and "open_to_anything" not in (my_profile.intent, p.intent):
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
        if department and (not p.show_department or department.lower() not in p.department.lower()):
            continue
        if graduation_year and (p.hide_graduation_year or p.graduation_year != graduation_year):
            continue
        if interest:
            p_interests = {i.lower() for i in (p.interests_json or [])}
            if interest.lower() not in p_interests:
                continue

        if music and not any(music.strip().casefold() in value.casefold()
                             for entries in music_categories(p).values() for value in entries):
            continue

        card = _to_card(
            my_profile,
            u,
            p,
            liked_note=incoming.note if incoming else None,
            liked_item_type=incoming.liked_item_type if incoming else None,
            liked_item_ref=incoming.liked_item_ref if incoming else None,
            poll_context=incoming.poll_context_json if incoming else None,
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
    music: str | None = Query(default=None, min_length=1, max_length=80),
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
        music=music,
        gender=gender,
        min_age=min_age,
        max_age=max_age,
        limit=limit,
    )


POSITIVE_ACTIONS = ("like", "super_note")


def _positive_swipe(db: Session, sender: int, recipient: int) -> Swipe | None:
    return db.query(Swipe).filter_by(from_user_id=sender, to_user_id=recipient).filter(
        Swipe.action.in_(POSITIVE_ACTIONS)
    ).first()


def _available_profile(viewer: User, target: User | None, blocked: set[int], liked_viewer: bool) -> bool:
    if not target or target.id == viewer.id or target.id in blocked:
        return False
    profile = target.profile
    me = viewer.profile
    if not (
        me and me.onboarding_completed and calculate_age(viewer.birth_date) >= 18
        and target.campus_id == viewer.campus_id and target.is_active and target.is_verified
        and not target.is_suspended and target.age_verified_18_plus and calculate_age(target.birth_date) >= 18
        and profile and profile.onboarding_completed and not profile.is_paused
        and (not profile.is_incognito or liked_viewer)
    ):
        return False
    return not (
        (me.exclude_same_department or profile.exclude_same_department)
        and me.department.casefold() == profile.department.casefold()
        or (me.exclude_same_year or profile.exclude_same_year)
        and me.graduation_year == profile.graduation_year
    )


def _pair_match(db: Session, first: int, second: int) -> Match | None:
    u1, u2 = sorted((first, second))
    return db.query(Match).filter_by(user1_id=u1, user2_id=u2).first()


def _like_card(viewer: User, target: User, swipe: Swipe | None, activity_at: datetime,
               incoming: bool, match_id: int | None = None) -> LikeCardOut:
    card = _to_card(viewer.profile, target, target.profile)
    return LikeCardOut(
        **card.model_dump(exclude={"liked_you_note", "liked_item_type", "liked_item_ref", "poll_context"}),
        liked_you_note=swipe.note if swipe else None,
        liked_item_type=swipe.liked_item_type if swipe else None,
        liked_item_ref=swipe.liked_item_ref if swipe else None,
        poll_context=swipe.poll_context_json if swipe else None,
        interaction_kind=swipe.action if swipe else None,
        activity_at=activity_at,
        unread=bool(incoming and swipe and not swipe.seen_at and not match_id),
        match_id=match_id,
    )


def _list_likes(db: Session, viewer: User, incoming: bool) -> list[LikeCardOut]:
    owner_column = Swipe.to_user_id if incoming else Swipe.from_user_id
    rows = db.query(Swipe).filter(owner_column == viewer.id, Swipe.action.in_(POSITIVE_ACTIONS)).order_by(
        Swipe.created_at.desc(), Swipe.id.desc()
    )
    blocked = get_blocked_user_ids(db, viewer.id)
    cards = []
    for swipe in rows:
        other_id = swipe.from_user_id if incoming else swipe.to_user_id
        target = db.get(User, other_id)
        if not _available_profile(viewer, target, blocked, incoming or bool(_positive_swipe(db, other_id, viewer.id))):
            continue
        if _pair_match(db, viewer.id, other_id):
            continue
        if incoming and db.query(Swipe).filter_by(from_user_id=viewer.id, to_user_id=other_id).first():
            continue
        cards.append(_like_card(viewer, target, swipe, swipe.created_at, incoming))
    return cards


@router.get("/likes-received", response_model=list[LikeCardOut])
def get_likes_received(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> list[LikeCardOut]:
    return _list_likes(db, current_user, incoming=True)


@router.get("/likes-sent", response_model=list[LikeCardOut])
def get_likes_sent(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> list[LikeCardOut]:
    return _list_likes(db, current_user, incoming=False)


@router.get("/likes-matched", response_model=list[LikeCardOut])
def get_likes_matched(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> list[LikeCardOut]:
    blocked = get_blocked_user_ids(db, current_user.id)
    matches = db.query(Match).filter(
        Match.is_active.is_(True),
        or_(Match.user1_id == current_user.id, Match.user2_id == current_user.id),
    ).order_by(Match.created_at.desc(), Match.id.desc())
    cards = []
    for match in matches:
        other_id = match.user2_id if match.user1_id == current_user.id else match.user1_id
        swipe = _positive_swipe(db, other_id, current_user.id)
        target = db.get(User, other_id)
        if _available_profile(current_user, target, blocked, bool(swipe)):
            cards.append(_like_card(current_user, target, swipe, match.created_at, True, match.id))
    return cards


def _start_interaction_write(db: Session) -> None:
    # Serialize the eligibility check, swipe and match as one SQLite write.
    if db.get_bind().dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")


@router.post("/likes-received/{sender_id}/seen", status_code=204)
def mark_like_seen(
    sender_id: int,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> None:
    _start_interaction_write(db)
    swipe = _positive_swipe(db, sender_id, current_user.id)
    if swipe and not swipe.seen_at:
        swipe.seen_at = datetime.now(timezone.utc)
    db.commit()


@router.delete("/likes-sent/{target_id}", status_code=204)
async def withdraw_like(
    target_id: int,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> None:
    _start_interaction_write(db)
    if _pair_match(db, current_user.id, target_id):
        raise HTTPException(status_code=409, detail="This interaction already has a match.")
    swipe = _positive_swipe(db, current_user.id, target_id)
    if swipe:
        db.delete(swipe)
    db.commit()
    if swipe:
        await ws_manager.send_to_user(target_id, "likes_changed", {})


def _validate_swipe(payload: SwipeRequest, profile: Profile) -> dict[str, str] | None:
    item_type, ref = payload.liked_item_type, payload.liked_item_ref
    daily = shared_answer(profile, daily_window()[0]) if item_type == "daily_answer" else None
    poll_context = None
    if item_type == "poll" and (poll := profile.poll_json):
        for index, answer in enumerate(poll["answers"]):
            if ref == f'{poll["id"]}:{index}':
                poll_context = {"question": poll["question"], "answer": answer}
                break
    valid = (
        poll_context is not None
        or (item_type in (None, "profile") and ref is None)
        or (item_type == "photo" and bool(ref) and any(photo["id"] == ref for photo in profile.photos_json or []))
        or (item_type == "daily_answer" and payload.action == "like" and daily and ref == daily["date"])
        or (item_type == "prompt" and bool(ref) and any(prompt["question"] == ref for prompt in profile.prompts_json or []))
    )
    if not valid or (payload.action == "pass" and (payload.note or item_type)):
        raise HTTPException(status_code=422, detail="Invalid profile interaction.")
    if payload.action == "super_note" and not (payload.note or "").strip():
        raise HTTPException(status_code=422, detail="Write a note before sending.")
    if payload.note:
        ok, err = check_text_safety(payload.note)
        if not ok:
            raise HTTPException(status_code=400, detail=err)

    return poll_context


@router.post("/swipe", response_model=SwipeResultOut)
async def swipe_user(
    payload: SwipeRequest,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> SwipeResultOut:
    _start_interaction_write(db)
    if not current_user.profile or not current_user.profile.onboarding_completed:
        raise HTTPException(status_code=403, detail="Complete onboarding before using Discovery.")
    if payload.target_user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot swipe on yourself.")

    blocked = get_blocked_user_ids(db, current_user.id)
    if payload.target_user_id in blocked:
        raise HTTPException(status_code=403, detail="Action unavailable.")
    target = db.get(User, payload.target_user_id)
    reciprocal = _positive_swipe(db, payload.target_user_id, current_user.id)
    if not _available_profile(current_user, target, blocked, bool(reciprocal)):
        raise HTTPException(status_code=404, detail="Student not found.")
    if current_user.profile.is_paused and payload.action != "pass":
        raise HTTPException(status_code=403, detail="Resume Discovery before sending a like.")
    if payload.liked_item_type == "daily_answer":
        _engagement_profile(current_user)
        _engagement_profile(target)
    poll_context = _validate_swipe(payload, target.profile)
    weekly = None
    if payload.weekly_period is not None:
        week_start, _ = _week_window()
        weekly = db.get(WeeklyPick, (current_user.id, week_start))
        if (payload.weekly_period != week_start or not weekly or weekly.candidate_id != target.id
                or payload.action not in ("like", "pass") or current_user.profile.is_paused):
            raise HTTPException(status_code=409, detail="Refresh Weekly Pick to see your current recommendation.")
        if weekly.decision and weekly.decision != payload.action:
            raise HTTPException(status_code=409, detail="You already responded to this Weekly Pick.")
        if not weekly.decision:
            if not _weekly_cards(db, current_user, only_user_id=target.id):
                raise HTTPException(status_code=409, detail="This Weekly Pick is no longer available.")
            weekly.decision = payload.action
    match = _pair_match(db, current_user.id, target.id)
    if match:
        if weekly:
            db.commit()
        return SwipeResultOut(
            matched=match.is_active and payload.action != "pass",
            match_id=match.id if match.is_active and payload.action != "pass" else None,
            compatibility_score=match.compatibility_score if match.is_active and payload.action != "pass" else None,
        )
    if payload.require_incoming and not reciprocal:
        raise HTTPException(status_code=409, detail="This incoming like is no longer available.")

    swipe = db.query(Swipe).filter_by(from_user_id=current_user.id, to_user_id=target.id).first()
    fields = (payload.action, (payload.note or "").strip() or None, payload.liked_item_type, payload.liked_item_ref)
    if swipe and (swipe.action, swipe.note, swipe.liked_item_type, swipe.liked_item_ref) == fields:
        if weekly:
            db.commit()
        return SwipeResultOut(matched=False)
    if payload.liked_item_type == "daily_answer":
        if swipe and swipe.action in POSITIVE_ACTIONS:
            raise HTTPException(status_code=409, detail="You already have an interaction with this student.")
        check_rate_limit(db, f"daily-like:{current_user.id}", max_requests=30, commit=False)
    notify_note = payload.action == "super_note" and (not swipe or swipe.action != "super_note")
    if not swipe:
        swipe = Swipe(from_user_id=current_user.id, to_user_id=target.id)
        db.add(swipe)
    swipe.action, swipe.note, swipe.liked_item_type, swipe.liked_item_ref = fields
    swipe.poll_context_json = poll_context
    swipe.created_at = datetime.now(timezone.utc)
    swipe.seen_at = None

    notification = None
    if reciprocal and payload.action in POSITIVE_ACTIONS:
        u1, u2 = sorted((current_user.id, target.id))
        score, _ = compute_compatibility(current_user.profile, target.profile)
        match = Match(user1_id=u1, user2_id=u2, origin="weekly_pick" if weekly else "swipe",
                      compatibility_score=score, is_active=True)
        db.add(match)
        db.flush()
        notification = Notification(user_id=target.id, type="match", title="New AfterClass match",
                                    body="You have a new mutual match.", link=f"/chat/{match.id}")
    elif notify_note:
        notification = Notification(user_id=target.id, type="match", title="New campus note",
                                    body="Open Likes to see your latest interactions.", link="/likes")
    if notification:
        notification = add_notification(db, notification)
    result = SwipeResultOut(matched=True, new_match=True, match_id=match.id, compatibility_score=score) if match else (
        SwipeResultOut(matched=False)
    )
    db.commit()
    if notification:
        await push_notification(notification)
    if payload.action in POSITIVE_ACTIONS:
        await ws_manager.send_to_user(target.id, "likes_changed", {})
    return result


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

    if not _available_profile(current_user, target_user, get_blocked_user_ids(db, current_user.id),
                              bool(_positive_swipe(db, last_pass.to_user_id, current_user.id))):
        return None
    return _to_card(my_profile, target_user, target_user.profile)


def _week_window(now: datetime | None = None) -> tuple[date, datetime]:
    local = (now or datetime.now(timezone.utc)).astimezone(CAMPUS_TIME)
    start = local.date() - timedelta(days=local.weekday())
    refresh = datetime.combine(start + timedelta(days=7), datetime.min.time(), tzinfo=CAMPUS_TIME)
    return start, refresh


def _weekly_cards(db: Session, viewer: User, only_user_id: int | None = None) -> list[DiscoveryCardOut]:
    matches = db.query(Match).filter(or_(Match.user1_id == viewer.id, Match.user2_id == viewer.id))
    unavailable = {row.user2_id if row.user1_id == viewer.id else row.user1_id for row in matches}
    rejected = db.query(WeeklyPick.candidate_id).filter(
        WeeklyPick.user_id == viewer.id, WeeklyPick.decision == "pass", WeeklyPick.candidate_id.is_not(None),
    )
    unavailable.update(candidate_id for (candidate_id,) in rejected)
    return _compute_feed(db, viewer, weekly=True, limit=None, only_user_id=only_user_id, excluded_ids=unavailable)


@router.get("/weekly-pick", response_model=WeeklyPickOut)
def get_weekly_pick(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> WeeklyPickOut:
    _start_interaction_write(db)
    start, refresh = _week_window()
    result = WeeklyPickOut(week_start=start, next_refresh_at=refresh)
    if not current_user.profile or not current_user.profile.onboarding_completed or current_user.profile.is_paused:
        return result
    existing = db.get(WeeklyPick, (current_user.id, start))
    if existing and existing.decision:
        result.decision = existing.decision
        return result
    card = None
    if existing and existing.candidate_id:
        card = next(iter(_weekly_cards(db, current_user, only_user_id=existing.candidate_id)), None)
    if card is None:
        cards = _weekly_cards(db, current_user)
        if not cards:
            return result
        earlier = {candidate_id for (candidate_id,) in db.query(WeeklyPick.candidate_id).filter(
            WeeklyPick.user_id == current_user.id,
        )}
        card = next((candidate for candidate in cards if candidate.user_id not in earlier), cards[0])
        if existing:
            existing.candidate_id = card.user_id
        else:
            db.add(WeeklyPick(user_id=current_user.id, week_start=start, candidate_id=card.user_id))
        db.commit()
    result.card = card
    result.reason = ("You chose the same relationship intention." if current_user.profile.intent == card.intent
                     else "One of you is open to different kinds of connections.")
    return result


def _engagement_profile(user: User) -> Profile:
    if not (user.profile and user.profile.onboarding_completed and user.campus.is_active
            and user.age_verified_18_plus and calculate_age(user.birth_date) >= 18):
        raise HTTPException(status_code=403, detail="Complete your verified campus profile first.")
    return user.profile


@router.get("/daily-question")
def get_daily_question(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    profile = _engagement_profile(current_user)
    day, question, refresh = daily_window()
    answers = []
    if not profile.is_paused:
        blocked = get_blocked_user_ids(db, current_user.id)
        positive = set(db.scalars(db.query(Swipe.from_user_id).filter(
            Swipe.to_user_id == current_user.id, Swipe.action.in_(POSITIVE_ACTIONS),
        ).statement))
        sent = {swipe.to_user_id: swipe for swipe in db.query(Swipe).filter_by(from_user_id=current_user.id)}
        matches = db.query(Match).filter(or_(Match.user1_id == current_user.id, Match.user2_id == current_user.id))
        pairs = {match.user2_id if match.user1_id == current_user.id else match.user1_id: match for match in matches}
        candidates = db.query(User).join(Profile).filter(
            User.campus_id == current_user.campus_id, User.age_verified_18_plus.is_(True),
            Profile.daily_answer_json["date"].as_string() == day,
        ).order_by(User.id)
        for student in candidates:
            if not _available_profile(current_user, student, blocked, student.id in positive):
                continue
            answer = shared_answer(student.profile, day)
            if not answer:
                continue
            match = pairs.get(student.id)
            swipe = sent.get(student.id)
            answers.append({
                "user_id": student.id, "display_name": student.profile.display_name, "answer": answer["answer"],
                "match_id": match.id if match and match.is_active else None,
                "can_like": match is None and (swipe is None or swipe.action == "pass"),
                "liked": bool(swipe and swipe.liked_item_type == "daily_answer" and swipe.liked_item_ref == day),
            })
            if len(answers) == 30:
                break
    own = profile.daily_answer_json
    return {"date": day, "question": question, "next_refresh_at": refresh,
            "my_answer": own if own and own.get("date") == day else None, "answers": answers}


@router.post("/daily-question")
def answer_daily_question(
    answer: str = Body(..., min_length=2, max_length=240),
    shared: bool = Body(False),
    question_date: date | None = Body(None),
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    _start_interaction_write(db)
    profile = _engagement_profile(current_user)
    day, question, _ = daily_window()
    if question_date is not None and question_date.isoformat() != day:
        raise HTTPException(status_code=409, detail="The question has refreshed. Load today's question to answer it.")
    answer = answer.strip()
    ok, err = check_text_safety(answer)
    if not ok or len(answer) < 2:
        raise HTTPException(status_code=400, detail=err or "Write at least two characters.")
    if shared and profile.is_paused:
        raise HTTPException(status_code=403, detail="Resume Discovery before sharing an answer.")
    check_rate_limit(db, f"daily-answer:{current_user.id}", max_requests=12, commit=False)
    profile.daily_answer_json = {"question": question, "answer": answer, "date": day, "shared": shared}
    db.commit()
    return profile.daily_answer_json


@router.delete("/daily-question", status_code=204)
def remove_daily_answer(
    question_date: date,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> None:
    _start_interaction_write(db)
    profile = _engagement_profile(current_user)
    if profile.daily_answer_json and profile.daily_answer_json.get("date") == question_date.isoformat():
        profile.daily_answer_json = None
        db.commit()


@router.get("/date-ideas")
def get_date_ideas(current_user: User = Depends(get_current_verified_user)) -> list[dict]:
    profile = _engagement_profile(current_user)
    saved = (profile.personality_json or {}).get("_saved_date_ideas", [])
    return [{**idea, "saved": idea["id"] in saved} for idea in campus_ideas(current_user.campus.slug)]


@router.put("/date-ideas/{idea_id}/bookmark")
def bookmark_date_idea(
    idea_id: str,
    saved: bool = Body(..., embed=True),
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    _start_interaction_write(db)
    profile = _engagement_profile(current_user)
    if not any(idea["id"] == idea_id for idea in campus_ideas(current_user.campus.slug)):
        raise HTTPException(status_code=404, detail="Campus idea unavailable.")
    check_rate_limit(db, f"date-idea-bookmark:{current_user.id}", max_requests=30, commit=False)
    metadata = dict(profile.personality_json or {})
    bookmarks = set(metadata.get("_saved_date_ideas", []))
    if saved:
        bookmarks.add(idea_id)
    else:
        bookmarks.discard(idea_id)
    metadata["_saved_date_ideas"] = sorted(bookmarks)
    profile.personality_json = metadata
    db.commit()
    return {"saved": saved}
