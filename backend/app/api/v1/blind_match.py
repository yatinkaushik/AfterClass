import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.v1.discovery import _available_profile, _pair_match
from app.api.v1.matches import _chat_write, _get_user_match
from app.core.database import get_db
from app.matching.engine import compute_compatibility
from app.matching.discovery import mutual_preferences
from app.matching.preferences import public_attributes
from app.models import BlindMatchMessage, BlindMatchQueue, BlindMatchSession, Block, Match, Message, Notification, Report, Profile, User
from app.moderation.guardrails import check_text_safety
from app.models.games import Game
from app.services.games import end_games
from app.services.experiences import close_match_experiences, signal_experiences
from app.schemas import BlindMessageCreate, ReportDetails
from app.security.deps import get_current_verified_user
from app.security.rate_limit import check_rate_limit
from app.services.notifications import add_notification, push_notification
from app.utils.profile_helpers import calculate_age, get_blocked_user_ids, serialize_preview
from app.websocket.manager import ws_manager
from app.services.double_dates import block_pair, signals as double_date_signals

router = APIRouter(prefix="/blind-match", tags=["blind-match"])

ALIASES = ("Amber", "Indigo", "Fern", "Slate", "Lilac", "Cedar", "Sage", "Ochre")
# Free-form profile interests can contain identifying text. Only share common, predefined topics.
SHAREABLE_TOPICS = {
    "art", "badminton", "books", "chess", "coffee", "cricket", "dance", "design", "filter coffee", "fitness",
    "football", "gaming", "indie music", "music", "photography", "poetry", "reading", "sketching", "travel", "writing",
}
QUEUE_LIFETIME = timedelta(minutes=15)


def _sessions(db: Session, user_id: int):
    return db.query(BlindMatchSession).filter(
        or_(BlindMatchSession.user1_id == user_id, BlindMatchSession.user2_id == user_id)
    )


def _partner(session: BlindMatchSession, user_id: int) -> int:
    return session.user2_id if session.user1_id == user_id else session.user1_id


def _ready(user: User) -> bool:
    p = user.profile
    return bool(p and p.onboarding_completed and p.blind_match_opt_in and not p.is_paused
                and not p.is_incognito and user.is_active and user.is_verified and not user.is_suspended
                and calculate_age(user.birth_date) >= 18)


def _pair_eligible(db: Session, viewer: User, other: User, blocked: set[int]) -> bool:
    if not (_ready(viewer) and _ready(other) and _available_profile(viewer, other, blocked, False)):
        return False
    if not mutual_preferences(viewer, other):
        return False
    existing = _pair_match(db, viewer.id, other.id)
    return not existing or existing.is_active


def _active(db: Session, user: User, session: BlindMatchSession) -> bool:
    if session.status != "active" or not session.mutual_queue:
        return False
    other = db.get(User, _partner(session, user.id))
    return bool(other and _pair_eligible(db, user, other, get_blocked_user_ids(db, user.id)))


def _require_session(db: Session, user: User, session_id: int, *, revealed: bool = False) -> BlindMatchSession:
    s = _sessions(db, user.id).filter_by(id=session_id).first()
    if s:
        if _active(db, user, s):
            return s
        if revealed and s.status == "revealed" and s.user1_reveal_consent and s.user2_reveal_consent and s.match_id:
            _get_user_match(db, s.match_id, user.id)
            return s
    raise HTTPException(status_code=404, detail="Blind Match conversation unavailable.")


def _compatibility(mine: Profile, other: Profile) -> dict:
    my_public, their_public = public_attributes(mine), public_attributes(other)
    my_interests = {v.strip().casefold() for v in my_public.get('hobbies', [])}
    their_interests = {v.strip().casefold() for v in their_public.get('hobbies', [])}
    shared = sorted(my_interests & their_interests & SHAREABLE_TOPICS)[:4]
    reasons = []
    if my_public.get('intent') and my_public.get('intent') == their_public.get('intent'):
        reasons.append("You chose similar relationship intentions.")
    if my_public.get('social_energy') and my_public.get('social_energy') == their_public.get('social_energy'):
        reasons.append("You prefer a similar social pace.")
    if shared:
        reasons.append("You have interests in common to start a conversation.")
    if not reasons:
        reasons.append("Your campus and discovery preferences align.")
    return {"compatibility_reasons": reasons, "shared_interests": shared}


def _session_card(db: Session, s: BlindMatchSession, me: User) -> dict:
    first = s.user1_id == me.id
    revealed = s.status == "revealed"
    other = db.get(User, _partner(s, me.id))
    return {
        "id": s.id, "status": s.status, "my_alias": s.alias1 if first else s.alias2,
        "other_alias": s.alias2 if first else s.alias1,
        "my_reveal_consent": s.user1_reveal_consent if first else s.user2_reveal_consent,
        "other_reveal_consent": s.user2_reveal_consent if first else s.user1_reveal_consent,
        **_compatibility(me.profile, other.profile),
        "match_id": s.match_id if revealed else None,
        "revealed_user": serialize_preview(other.profile) if revealed else None,
    }


async def notify_blind_change(*users: int) -> None:
    for user_id in users:
        await ws_manager.send_to_user(user_id, "blind_match_changed", {})


@router.get("/status")
def get_blind_match_status(current_user: User = Depends(get_current_verified_user),
                           db: Session = Depends(get_db)) -> dict:
    user_id = current_user.id
    queue = db.get(BlindMatchQueue, user_id)
    cutoff = datetime.now(timezone.utc) - QUEUE_LIFETIME
    waiting = _ready(current_user) and bool(queue and queue.joined_at.replace(tzinfo=timezone.utc) >= cutoff)
    card = None
    for session in _sessions(db, user_id).filter(
        BlindMatchSession.status.in_(["active", "revealed"])
    ).order_by(BlindMatchSession.id.desc()):
        if waiting and session.status == "revealed":
            continue
        try:
            _require_session(db, current_user, session.id, revealed=True)
        except HTTPException:
            continue
        card = _session_card(db, session, current_user)
        break
    return {
        "opted_in": bool(current_user.profile and current_user.profile.blind_match_opt_in),
        "eligible": _ready(current_user), "waiting": waiting, "session": card,
    }


def end_blind_activity(db: Session, user_id: int) -> list[int]:
    db.query(BlindMatchQueue).filter_by(user_id=user_id).delete()
    affected = []
    for session in _sessions(db, user_id).filter_by(status="active", mutual_queue=True):
        session.status = "left"
        affected.append(_partner(session, user_id))
    return affected


@router.put("/preference")
async def set_preference(enabled: bool = Body(..., embed=True), current_user: User = Depends(get_current_verified_user),
                         db: Session = Depends(get_db)) -> dict:
    _chat_write(db)
    profile = current_user.profile
    if not profile or not profile.onboarding_completed:
        raise HTTPException(status_code=403, detail="Complete your profile first.")
    profile.blind_match_opt_in = enabled
    affected = end_blind_activity(db, current_user.id) if not enabled else []
    db.commit()
    await notify_blind_change(*affected)
    return {"opted_in": enabled}


@router.post("/join", status_code=201)
async def join_blind_match(current_user: User = Depends(get_current_verified_user),
                           db: Session = Depends(get_db)) -> dict:
    _chat_write(db)
    user_id = current_user.id
    if not _ready(current_user):
        raise HTTPException(status_code=403, detail="Opt in and enable Discovery before joining.")
    for s in _sessions(db, user_id).filter_by(status="active", mutual_queue=True):
        if _active(db, current_user, s):
            return _session_card(db, s, current_user)
        s.status = "left"
    check_rate_limit(db, f"blind-queue:{user_id}", max_requests=8, commit=False)
    cutoff = datetime.now(timezone.utc) - QUEUE_LIFETIME
    db.query(BlindMatchQueue).filter(BlindMatchQueue.joined_at < cutoff).delete()
    blocked = get_blocked_user_ids(db, user_id)
    previous = {_partner(row, user_id) for row in _sessions(db, user_id)}
    candidates = []
    for waiting in db.query(BlindMatchQueue).filter(BlindMatchQueue.user_id != user_id).order_by(BlindMatchQueue.joined_at):
        other = db.get(User, waiting.user_id)
        if (other.id in previous or not _pair_eligible(db, current_user, other, blocked)
                or _pair_match(db, user_id, other.id)
                or _sessions(db, other.id).filter_by(status="active", mutual_queue=True).first()):
            continue
        score, _ = compute_compatibility(current_user.profile, other.profile)
        candidates.append((score, other))
    if not candidates:
        if db.get(BlindMatchQueue, user_id) is None:
            db.add(BlindMatchQueue(user_id=user_id))
        db.commit()
        return {"status": "waiting"}

    other = max(candidates, key=lambda pair: pair[0])[1]
    other_id = other.id
    aliases = secrets.SystemRandom().sample(ALIASES, 2)
    s = BlindMatchSession(user1_id=user_id, user2_id=other_id, alias1=aliases[0], alias2=aliases[1],
                          status="active", mutual_queue=True,
                          compatibility_json=_compatibility(current_user.profile, other.profile))
    db.add(s)
    db.query(BlindMatchQueue).filter(BlindMatchQueue.user_id.in_([user_id, other_id])).delete()
    db.commit()
    result = _session_card(db, s, current_user)
    await notify_blind_change(other_id)
    return result


@router.delete("/queue", status_code=204)
def cancel_wait(current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)) -> None:
    _chat_write(db)
    db.query(BlindMatchQueue).filter_by(user_id=current_user.id).delete()
    db.commit()


def _message(message: BlindMatchMessage, s: BlindMatchSession, user_id: int) -> dict:
    mine = message.sender_id == user_id
    return {"id": message.id, "is_mine": mine, "sender_alias": s.alias1 if message.sender_id == s.user1_id else s.alias2,
            "content": message.content, "created_at": message.created_at.isoformat(),
            "client_id": message.client_id if mine else None}


@router.get("/{session_id}/messages")
def get_blind_messages(session_id: int, before_id: int | None = Query(default=None, gt=0, le=2**63-1),
                       current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)) -> list[dict]:
    s = _require_session(db, current_user, session_id)
    query = db.query(BlindMatchMessage).filter_by(session_id=session_id)
    if before_id is not None:
        query = query.filter(BlindMatchMessage.id < before_id)
    return [_message(row, s, current_user.id) for row in reversed(query.order_by(BlindMatchMessage.id.desc()).limit(40).all())]


@router.post("/{session_id}/messages", status_code=201)
async def send_blind_message(session_id: int, payload: BlindMessageCreate, current_user: User = Depends(get_current_verified_user),
                             db: Session = Depends(get_db)) -> dict:
    _chat_write(db)
    s = _require_session(db, current_user, session_id)
    content = payload.content.strip()
    client_id = str(payload.client_id) if payload.client_id else None
    if client_id:
        existing = db.query(BlindMatchMessage).filter_by(session_id=s.id, sender_id=current_user.id, client_id=client_id).first()
        if existing:
            if existing.content != content:
                raise HTTPException(status_code=409, detail="This send ID was already used.")
            return _message(existing, s, current_user.id)
    safe, error = check_text_safety(content)
    if not content or not safe:
        raise HTTPException(status_code=400, detail=error or "Write a message first.")
    check_rate_limit(db, f"blind-messages:{current_user.id}", max_requests=30, commit=False)
    row = BlindMatchMessage(session_id=s.id, sender_id=current_user.id, content=content, client_id=client_id)
    db.add(row)
    db.flush()
    result = _message(row, s, current_user.id)
    other_id = _partner(s, current_user.id)
    db.commit()
    await notify_blind_change(other_id)
    return result


@router.post("/{session_id}/reveal")
@router.delete("/{session_id}/reveal")
async def consent_reveal(session_id: int, request: Request,
                         current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)) -> dict:
    _chat_write(db)
    s = _require_session(db, current_user, session_id, revealed=True)
    consent = request.method == "POST"
    if s.status == "revealed":
        if not consent:
            raise HTTPException(status_code=409, detail="Both identities are already revealed.")
        return _session_card(db, s, current_user)
    other_id = _partner(s, current_user.id)
    if s.user1_id == current_user.id:
        s.user1_reveal_consent = consent
    else:
        s.user2_reveal_consent = consent
    notification = None
    if s.user1_reveal_consent and s.user2_reveal_consent:
        u1, u2 = sorted([s.user1_id, s.user2_id])
        match = _pair_match(db, u1, u2)
        if not match:
            score, _ = compute_compatibility(current_user.profile, db.get(User, other_id).profile)
            match = Match(user1_id=u1, user2_id=u2, origin="blind_match", compatibility_score=score, is_active=True)
            db.add(match)
            db.flush()
        for item in db.query(BlindMatchMessage).filter_by(session_id=s.id).order_by(BlindMatchMessage.id):
            db.add(Message(match_id=match.id, sender_id=item.sender_id, content=item.content,
                           created_at=item.created_at, is_read=True))
        s.match_id = match.id
        s.status = "revealed"
        notification = Notification(user_id=other_id, type="match", title="Blind Match revealed",
                                    body="You both chose to reveal. Continue your conversation in Chats.",
                                    link=f"/chat/{match.id}")
        notification = add_notification(db, notification)
    db.commit()
    result = _session_card(db, s, current_user)
    await notify_blind_change(other_id)
    if notification:
        await push_notification(notification)
    if s.status == "revealed":
        await ws_manager.send_to_user(other_id, "conversations_changed", {})
    return result


@router.post("/{session_id}/leave", status_code=204)
async def leave_blind_match(session_id: int, current_user: User = Depends(get_current_verified_user),
                            db: Session = Depends(get_db)) -> None:
    _chat_write(db)
    s = _sessions(db, current_user.id).filter_by(id=session_id).first()
    if not s or s.status not in ("active", "revealed"):
        raise HTTPException(status_code=404, detail="Blind Match conversation unavailable.")
    other_id = _partner(s, current_user.id)
    if s.status == "revealed":
        raise HTTPException(status_code=409, detail="Manage this conversation in Chats.")
    s.status = "left"
    db.commit()
    await notify_blind_change(other_id)


@router.post("/{session_id}/block", status_code=204)
async def block_partner(session_id: int, current_user: User = Depends(get_current_verified_user),
                        db: Session = Depends(get_db)) -> None:
    _chat_write(db)
    s = _require_session(db, current_user, session_id)
    other_id = _partner(s, current_user.id)
    db.add(Block(blocker_id=current_user.id, blocked_id=other_id, anonymous=True))
    double_date_people = block_pair(db, current_user.id, other_id, datetime.now(timezone.utc))
    match = _pair_match(db, current_user.id, other_id)
    if match:
        match.is_active = False
        now = datetime.now(timezone.utc)
        end_games(db, Game.match_id == match.id, now)
        close_match_experiences(db, match.id, now)
    s.status = "left"
    db.commit()
    await notify_blind_change(other_id)
    await double_date_signals(double_date_people, revoke=True)
    if match:
        await ws_manager.send_to_user(other_id, "conversations_changed", {})
        await signal_experiences({current_user.id, other_id}, revoke=True)


@router.post("/{session_id}/report", status_code=204)
def report_partner(session_id: int, report: ReportDetails,
                   current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)) -> None:
    _chat_write(db)
    s = _require_session(db, current_user, session_id)
    check_rate_limit(db, f"blind-report:{current_user.id}", max_requests=5, commit=False)
    if len(report.details.strip()) < 5:
        raise HTTPException(status_code=422, detail="Add at least five characters of detail.")
    db.add(Report(reporter_id=current_user.id, reported_user_id=_partner(s, current_user.id),
                  category=report.category, details=f"Blind Match session {s.id}: {report.details.strip()}"))
    db.commit()
