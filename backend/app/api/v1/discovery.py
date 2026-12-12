from datetime import date, datetime, timedelta, timezone
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.matching.discovery import (
    POSITIVE_ACTIONS, BrowseFilters, Candidate, available_profile as _available_profile,
    candidate_page, mutual_preferences, reported,
)
from app.matching.engine import compute_compatibility, recommendation_signals
from app.matching.preferences import allows_dealbreakers, public_attributes
from app.models import Match, Message, Notification, Profile, Swipe, User, WeeklyPick
from app.models.models import DailyRecommendation
from app.moderation.guardrails import check_text_safety
from app.schemas import (
    Collection,
    DiscoveryCardOut,
    DiscoveryPageOut,
    LikeCardOut,
    PhotoItem,
    PromptItem,
    SwipeRequest,
    SwipeResultOut,
    VoicePrompt,
    WeeklyPickOut,
)
from app.security.deps import get_current_verified_user
from app.schemas.music import public_music
from app.services.notifications import add_notification, push_notification
from app.services.date_ideas import IDEAS
from app.services.moment_lifecycle import moment_notice, signals as moment_signals
from app.services.moments import missing as moment_missing, require_view
from app.services.features import COLLECTIONS, availability, feature_gate, require
from app.services.campus_engagement import CAMPUS_TIME, campus_ideas, campus_timezone, daily_window, shared_answer
from app.security.rate_limit import check_rate_limit
from app.utils.profile_helpers import discovery_age_range, calculate_age, get_blocked_user_ids, voice_prompt
from app.websocket.manager import ws_manager
from uuid import NAMESPACE_URL, uuid5

router = APIRouter(prefix="/discovery", tags=["discovery"])

def _to_card(
    me: Profile,
    target_user: User,
    target_profile: Profile,
    liked_note: str | None = None,
    liked_item_type: str | None = None,
    liked_item_ref: str | None = None,
    poll_context: dict[str, str] | None = None,
    candidate: Candidate | None = None,
    *,
    flags: dict[str, bool],
) -> DiscoveryCardOut:
    signals = candidate.signals if candidate and flags["music_chemistry"] else recommendation_signals(
        me, target_profile, include_music=flags["music_chemistry"],
    )
    if (liked_item_type == "moment" and not flags["campus_moments"]
            or liked_item_type == "daily_answer" and not flags["daily_question"]):
        liked_item_type, liked_item_ref = None, None
    public = public_attributes(target_profile)
    voice = voice_prompt(target_user) if candidate is None else (
        VoicePrompt(id=candidate.voice_id, url=f"/uploads/voice/{candidate.voice_id}",
                    duration_ms=candidate.voice_duration_ms) if candidate.voice_id else None
    )
    return DiscoveryCardOut(
        user_id=target_user.id,
        poll=target_profile.poll_json,
        voice=voice,
        attributes={key: values for key, values in public.items() if key not in ('hobbies', 'intent')},
        poll_context=poll_context,
        display_name=target_profile.display_name,
        pronouns=target_profile.pronouns,
        age=calculate_age(target_user.birth_date),
        gender=target_profile.gender,
        department=target_profile.department if target_profile.show_department else None,
        degree_level=target_profile.degree_level,
        graduation_year=None if target_profile.hide_graduation_year else target_profile.graduation_year,
        bio=target_profile.bio,
        intent=next(iter(public.get("intent", [])), ""),
        prompts=[PromptItem(**p) for p in (target_profile.prompts_json or [])],
        interests=public.get("hobbies", []),
        music_taste=(public_music(target_profile.music_taste_json) if flags["music_chemistry"]
                     else public_music(None).model_copy(update={"visible": False})),
        daily_answer=shared_answer(target_profile) if flags["daily_question"] else None,
        photos=[PhotoItem(**ph) for ph in (target_profile.photos_json or [])],
        campus_name=target_user.campus.short_name,
        photo_verified=target_profile.photo_verified,
        compatibility_reasons=signals.reasons,
        shared_interests=signals.interests,
        shared_music=list(dict.fromkeys(item for _, item in signals.music)),
        liked_you_note=liked_note,
        liked_item_type=liked_item_type,
        liked_item_ref=liked_item_ref if liked_item_type != "moment" else None,
    )


def _candidate_card(viewer: User, candidate: Candidate, flags: dict[str, bool]) -> DiscoveryCardOut:
    incoming = candidate.incoming
    return _to_card(
        viewer.profile, candidate.user, candidate.user.profile,
        liked_note=incoming.note if incoming else None,
        liked_item_type=incoming.liked_item_type if incoming else None,
        liked_item_ref=incoming.liked_item_ref if incoming else None,
        poll_context=incoming.poll_context_json if incoming else None,
        candidate=candidate,
        flags=flags,
    )


def _day_window(viewer: User, now: datetime | None = None) -> tuple[date, datetime]:
    local = (now or datetime.now(timezone.utc)).astimezone(campus_timezone(viewer.campus.timezone_name))
    day = local.date()
    refresh = datetime.combine(day + timedelta(days=1), datetime.min.time(), tzinfo=local.tzinfo)
    return day, refresh


def _daily_candidate(db: Session, viewer: User, day: date, refresh: datetime) -> Candidate | None:
    _start_interaction_write(db)
    db.expire_all()
    include_music = availability(db, viewer.campus_id)["music_chemistry"]
    saved = db.get(DailyRecommendation, viewer.id)
    if saved and saved.day == day:
        if saved.candidate_id is None:
            return None
        cards, _ = candidate_page(db, viewer, day, refresh, "most-compatible", BrowseFilters(),
                                  only=saved.candidate_id, include_music=include_music)
        return next(iter(cards), None)

    cards, _ = candidate_page(db, viewer, day, refresh, "most-compatible", BrowseFilters(), size=144,
                              include_music=include_music)
    week_start, _ = _week_window()
    weekly = db.get(WeeklyPick, (viewer.id, week_start))
    history = saved.recent_ids if saved else []
    history_order = {user_id: len(history) - index for index, user_id in enumerate(history)}
    selected = min(cards, key=lambda candidate: (
        bool(weekly and candidate.user.id == weekly.candidate_id), history_order.get(candidate.user.id, 0),
    ), default=None)
    if not saved:
        saved = DailyRecommendation(user_id=viewer.id)
        db.add(saved)
    saved.day = day
    saved.candidate_id = selected.user.id if selected else None
    if selected:
        saved.recent_ids = [selected.user.id, *(other for other in history if other != selected.user.id)][:5]
    else:
        saved.recent_ids = history
    db.commit()
    return selected


@router.get("/collection/{collection}", response_model=DiscoveryPageOut)
def get_discovery_collection(
    collection: Collection,
    response: Response,
    cursor: str | None = Query(default=None, pattern=r"^[1-9][0-9]{0,17}:[1-9][0-9]{0,17}$"),
    intent: str | None = Query(default=None, max_length=32),
    department: str | None = Query(default=None, max_length=80),
    music: str | None = Query(default=None, max_length=80),
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> DiscoveryPageOut:
    flags = availability(db, current_user.campus_id)
    if collection in COLLECTIONS:
        require(flags, COLLECTIONS[collection])
    if music:
        require(flags, "music_chemistry")
    response.headers["Cache-Control"] = "private, no-store"
    day, refresh = _day_window(current_user)
    profile = current_user.profile
    page = DiscoveryPageOut(day=day, refresh_at=refresh)
    if not profile or not profile.onboarding_completed or profile.is_paused or not current_user.campus.is_active:
        return page
    page.has_dealbreakers = any(rule["mode"] == "dealbreaker"
                                for rule in (profile.discovery_json or {}).get("matching", {}).values())
    filters = BrowseFilters(intent=intent, department=department, music=music)
    if collection == "most-compatible":
        candidate = _daily_candidate(db, current_user, day, refresh)
        if candidate and filters.includes(candidate.user):
            page.cards = [_candidate_card(current_user, candidate, flags)]
        return page
    candidates, page.next_cursor = candidate_page(db, current_user, day, refresh, collection, filters,
                                                  cursor=cursor, include_music=flags["music_chemistry"])
    page.cards = [_candidate_card(current_user, candidate, flags) for candidate in candidates]
    return page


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
    flags = availability(db, current_user.campus_id)
    if music:
        require(flags, "music_chemistry")
    day, refresh = _day_window(current_user)
    filters = BrowseFilters(intent, department, graduation_year, interest, music, gender, min_age, max_age)
    candidates, _ = candidate_page(db, current_user, day, refresh, "for-you", filters, size=max(96, limit),
                                  include_music=flags["music_chemistry"])
    return [_candidate_card(current_user, candidate, flags) for candidate in candidates[:limit]]


def _positive_swipe(db: Session, sender: int, recipient: int) -> Swipe | None:
    return db.query(Swipe).filter_by(from_user_id=sender, to_user_id=recipient).filter(
        Swipe.action.in_(POSITIVE_ACTIONS)
    ).first()


def _pair_match(db: Session, first: int, second: int) -> Match | None:
    u1, u2 = sorted((first, second))
    return db.query(Match).filter_by(user1_id=u1, user2_id=u2).first()


def _like_card(viewer: User, target: User, swipe: Swipe | None, activity_at: datetime,
               incoming: bool, match_id: int | None = None, *, flags: dict[str, bool]) -> LikeCardOut:
    card = _to_card(viewer.profile, target, target.profile, liked_item_type=swipe.liked_item_type if swipe else None,
                    liked_item_ref=swipe.liked_item_ref if swipe else None, flags=flags)
    return LikeCardOut(
        **card.model_dump(exclude={"liked_you_note", "liked_item_type", "liked_item_ref", "poll_context"}),
        liked_you_note=swipe.note if swipe else None,
        liked_item_type=card.liked_item_type,
        liked_item_ref=card.liked_item_ref,
        poll_context=swipe.poll_context_json if swipe else None,
        interaction_kind=swipe.action if swipe else None,
        activity_at=activity_at,
        unread=bool(incoming and swipe and not swipe.seen_at and not match_id),
        match_id=match_id,
    )


def _list_likes(db: Session, viewer: User, incoming: bool) -> list[LikeCardOut]:
    flags = availability(db, viewer.campus_id)
    owner_column = Swipe.to_user_id if incoming else Swipe.from_user_id
    rows = db.query(Swipe).filter(owner_column == viewer.id, Swipe.action.in_(POSITIVE_ACTIONS)).order_by(
        Swipe.created_at.desc(), Swipe.id.desc()
    )
    blocked = get_blocked_user_ids(db, viewer.id)
    cards = []
    for swipe in rows:
        if (swipe.liked_item_type == "moment" and not flags["campus_moments"]) or (swipe.liked_item_type == "daily_answer" and not flags["daily_question"]):
            continue
        other_id = swipe.from_user_id if incoming else swipe.to_user_id
        target = db.get(User, other_id)
        if not _available_profile(viewer, target, blocked, incoming or bool(_positive_swipe(db, other_id, viewer.id))):
            continue
        if _pair_match(db, viewer.id, other_id):
            continue
        if incoming and db.query(Swipe).filter_by(from_user_id=viewer.id, to_user_id=other_id).first():
            continue
        cards.append(_like_card(viewer, target, swipe, swipe.created_at, incoming, flags=flags))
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
    flags = availability(db, current_user.campus_id)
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
            cards.append(_like_card(current_user, target, swipe, match.created_at, True, match.id, flags=flags))
    return cards


def _start_interaction_write(db: Session) -> None:
    # Serialize the eligibility check, swipe and match as one SQLite write.
    if db.get_bind().dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")


@router.post("/likes-received/{sender_id}/seen", status_code=204)
async def mark_like_seen(
    sender_id: int,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> None:
    _start_interaction_write(db)
    swipe = _positive_swipe(db, sender_id, current_user.id)
    if swipe and not swipe.seen_at:
        swipe.seen_at = datetime.now(timezone.utc)
    db.commit()
    await ws_manager.send_to_user(current_user.id, "likes_changed", {})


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
        if swipe.liked_item_type == "moment":
            await moment_signals({target_id}, revoke=True)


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
        or (item_type == "moment" and payload.action == "like" and payload.confirm_moment_interest and bool(ref))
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
    db.expire_all()
    flags = availability(db, current_user.campus_id)
    for key, enabled in (
        (COLLECTIONS.get(payload.collection), True),
        ("weekly_pick", payload.weekly_period is not None),
        ("daily_question", payload.daily_period is not None or payload.liked_item_type == "daily_answer"),
        ("campus_moments", payload.liked_item_type == "moment"),
    ):
        if key and enabled:
            require(flags, key)
    if payload.weekly_period and (payload.daily_period or payload.collection):
        raise HTTPException(422, 'Choose one recommendation context.')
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
    if not allows_dealbreakers(current_user.profile, target.profile):
        raise HTTPException(404, "Student not found.")
    if payload.collection or payload.weekly_period or payload.daily_period:
        social = payload.browse_intent if not payload.weekly_period and payload.collection != "most-compatible" else None
        if (not mutual_preferences(current_user, target, social)
                or reported(db, current_user.id, target.id)
                or social and not BrowseFilters(intent=social).includes(target)):
            raise HTTPException(404, "Student not found.")
    if payload.liked_item_type == "daily_answer":
        _engagement_profile(current_user)
        _engagement_profile(target)
    moment = None
    if payload.liked_item_type == "moment":
        if not payload.confirm_moment_interest or payload.action != "like" or any((
            payload.weekly_period, payload.daily_period, payload.collection, payload.browse_intent, payload.require_incoming,
        )):
            raise HTTPException(422, "Confirm the contextual like before sending.")
        moment, peers, _ = require_view(db, payload.liked_item_ref or "", current_user, datetime.now(timezone.utc))
        if (moment.author_id != target.id or target.id in peers.matches or peers.campus.get(target.id)
                or not mutual_preferences(current_user, target)):
            raise moment_missing()
        if reciprocal or _pair_match(db, current_user.id, target.id):
            raise HTTPException(409, "Review your existing interactions with this student in Likes.")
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
    if payload.collection == "most-compatible" or payload.daily_period is not None:
        day, refresh = _day_window(current_user)
        saved = db.get(DailyRecommendation, current_user.id)
        if (payload.daily_period != day or not saved or saved.day != day or saved.candidate_id != target.id
                or current_user.profile.is_paused or swipe is not None
                or not candidate_page(db, current_user, day, refresh, "most-compatible", BrowseFilters(),
                                      only=target.id, include_music=flags["music_chemistry"])[0]):
            raise HTTPException(409, "Refresh Most Compatible to see your current recommendation.")
    if payload.collection == "second-chance" and (
        not swipe or swipe.action != "pass" or swipe.second_chance_dismissed
    ):
        raise HTTPException(409, "This profile is no longer in Second Chance.")
    if swipe and swipe.action == "pass" and reported(db, current_user.id, target.id):
        raise HTTPException(404, "Student not found.")
    dismiss_second_chance = payload.collection == "second-chance" and payload.action == "pass"
    fields = (payload.action, (payload.note or "").strip() or None, payload.liked_item_type, payload.liked_item_ref)
    if swipe and not dismiss_second_chance and (swipe.action, swipe.note, swipe.liked_item_type, swipe.liked_item_ref) == fields:
        if weekly:
            db.commit()
        return SwipeResultOut(matched=False)
    if payload.liked_item_type in {"daily_answer", "moment"}:
        if swipe and swipe.action in POSITIVE_ACTIONS:
            raise HTTPException(status_code=409, detail="You already have an interaction with this student.")
        rate_bucket = "moment-like" if moment else "daily-like"
        check_rate_limit(db, f"{rate_bucket}:{current_user.id}", max_requests=10 if moment else 30,
                         window_seconds=3600 if moment else 60, commit=False)
    notify_note = payload.action == "super_note" and (not swipe or swipe.action != "super_note")
    if not swipe:
        swipe = Swipe(from_user_id=current_user.id, to_user_id=target.id)
        db.add(swipe)
    swipe.action, swipe.note, swipe.liked_item_type, swipe.liked_item_ref = fields
    swipe.poll_context_json = poll_context
    swipe.second_chance_dismissed = dismiss_second_chance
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
        # Carry each original compliment into the new chat once. Context is a
        # reference and is re-authorized against the owner's current profile.
        for interaction in db.query(Swipe).filter(
            Swipe.from_user_id.in_((u1, u2)), Swipe.to_user_id.in_((u1, u2)),
            Swipe.action.in_(POSITIVE_ACTIONS), Swipe.note.is_not(None),
        ).all():
            context = None
            if interaction.liked_item_type in {"photo", "prompt"} and interaction.liked_item_ref:
                context = {"kind": interaction.liked_item_type, "ref": interaction.liked_item_ref,
                           "owner_id": interaction.to_user_id}
            db.add(Message(
                match_id=match.id, sender_id=interaction.from_user_id, content=interaction.note,
                message_type="text", client_id=str(uuid5(NAMESPACE_URL, f"afterclass-swipe-note:{interaction.id}")),
                profile_context_json=context,
            ))
        notification = Notification(user_id=target.id, type="match", title="New AfterClass match",
                                    body="You have a new mutual match.", link=f"/chat/{match.id}")
    elif notify_note:
        notification = Notification(user_id=target.id, type="match", title="New campus note",
                                    body="Open Likes to see your latest interactions.", link="/likes")
    if moment:
        notification = moment_notice(db, moment, target, current_user.id, "like",
                                     "Someone liked your Campus Moment", link="/likes")
    elif notification:
        notification = add_notification(db, notification)
    result = SwipeResultOut(matched=True, new_match=True, match_id=match.id, compatibility_score=score) if match else (
        SwipeResultOut(matched=False)
    )
    db.commit()
    if notification:
        await push_notification(notification)
    if payload.action in POSITIVE_ACTIONS:
        await ws_manager.send_to_user(target.id, "likes_changed", {})
    await ws_manager.send_to_user(current_user.id, "likes_changed", {})
    if result.match_id:
        await ws_manager.send_to_user(current_user.id, "conversation_updated", {"match_id": result.match_id})
        await ws_manager.send_to_user(target.id, "conversation_updated", {"match_id": result.match_id})
    return result


@router.post("/undo", response_model=DiscoveryCardOut | None)
def undo_last_pass(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> DiscoveryCardOut | None:
    _start_interaction_write(db)
    my_profile = current_user.profile
    last_pass = (
        db.query(Swipe)
        .filter(Swipe.from_user_id == current_user.id, Swipe.action == "pass")
        .order_by(Swipe.created_at.desc(), Swipe.id.desc())
        .first()
    )
    if not last_pass or not my_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No recent pass to undo.")

    target_user = db.get(User, last_pass.to_user_id)
    if (my_profile.is_paused or reported(db, current_user.id, last_pass.to_user_id)
            or not _available_profile(current_user, target_user, get_blocked_user_ids(db, current_user.id),
                                      bool(_positive_swipe(db, last_pass.to_user_id, current_user.id)))
            or not mutual_preferences(current_user, target_user)):
        return None
    db.delete(last_pass)
    db.commit()
    return _to_card(my_profile, target_user, target_user.profile, flags=availability(db, current_user.campus_id))


def _week_window(now: datetime | None = None) -> tuple[date, datetime]:
    local = (now or datetime.now(timezone.utc)).astimezone(CAMPUS_TIME)
    start = local.date() - timedelta(days=local.weekday())
    refresh = datetime.combine(start + timedelta(days=7), datetime.min.time(), tzinfo=CAMPUS_TIME)
    return start, refresh


def _weekly_cards(db: Session, viewer: User, only_user_id: int | None = None) -> list[DiscoveryCardOut]:
    day, refresh = _day_window(viewer)
    rejected = db.query(WeeklyPick.candidate_id).filter(
        WeeklyPick.user_id == viewer.id, WeeklyPick.decision == "pass",
        WeeklyPick.candidate_id.is_not(None),
    ).order_by(WeeklyPick.week_start.desc()).limit(52)
    flags = availability(db, viewer.campus_id)
    cards, _ = candidate_page(db, viewer, day, refresh, "weekly", BrowseFilters(), only=only_user_id,
                              size=144, excluded={candidate_id for (candidate_id,) in rejected},
                              include_music=flags["music_chemistry"])
    return [_candidate_card(viewer, candidate, flags) for candidate in cards]


@router.get("/weekly-pick", response_model=WeeklyPickOut, dependencies=[feature_gate("weekly_pick")])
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
        ).order_by(WeeklyPick.week_start.desc()).limit(52)}
        daily = db.get(DailyRecommendation, current_user.id)
        if daily and daily.day == _day_window(current_user)[0]:
            earlier.add(daily.candidate_id)
        card = next((candidate for candidate in cards if candidate.user_id not in earlier), cards[0])
        if existing:
            existing.candidate_id = card.user_id
        else:
            db.add(WeeklyPick(user_id=current_user.id, week_start=start, candidate_id=card.user_id))
        db.commit()
    result.card = card
    result.reason = next(iter(card.compatibility_reasons), "A campus profile selected for this week.")
    return result


def _engagement_profile(user: User) -> Profile:
    if not (user.profile and user.profile.onboarding_completed and user.campus.is_active
            and user.age_verified_18_plus and calculate_age(user.birth_date) >= 18):
        raise HTTPException(status_code=403, detail="Complete your verified campus profile first.")
    return user.profile


@router.get("/daily-question", dependencies=[feature_gate("daily_question")])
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


@router.post("/daily-question", dependencies=[feature_gate("daily_question")])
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


@router.delete("/daily-question", status_code=204, dependencies=[feature_gate("daily_question")])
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


@router.get("/date-ideas", dependencies=[feature_gate("campus_date_ideas")])
def get_date_ideas(current_user: User = Depends(get_current_verified_user)) -> list[dict]:
    profile = _engagement_profile(current_user)
    saved = (profile.personality_json or {}).get("_saved_date_ideas", [])
    return [{**idea, "saved": idea["id"] in saved} for idea in campus_ideas(current_user.campus.slug)]


@router.put("/date-ideas/{idea_id}/bookmark", dependencies=[feature_gate("campus_date_ideas")])
def bookmark_date_idea(
    idea_id: str,
    saved: bool = Body(..., embed=True),
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    _start_interaction_write(db)
    profile = _engagement_profile(current_user)
    if idea_id not in IDEAS and not any(idea["id"] == idea_id for idea in campus_ideas(current_user.campus.slug)):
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
