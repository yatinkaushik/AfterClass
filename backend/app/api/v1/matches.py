from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, case, func, or_
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.models import Match, Message, Notification, Profile, Swipe, User
from app.matching.engine import shared_music_taste
from app.matching.preferences import normalize, public_attributes
from app.moderation.guardrails import check_text_safety
from app.schemas import MatchOut, MessageCreate, MessageOut
from app.security.deps import get_current_verified_user
from app.security.rate_limit import check_rate_limit
from app.services.notifications import add_notification, push_notification
from app.utils.profile_helpers import calculate_age, get_blocked_user_ids, serialize_preview
from app.websocket.manager import ws_manager

router = APIRouter(prefix="/matches", tags=["matches"])


def _get_user_match(db: Session, match_id: int, user_id: int) -> Match:
    match = db.query(Match).filter(
        Match.id == match_id, Match.is_active.is_(True),
        or_(Match.user1_id == user_id, Match.user2_id == user_id),
    ).first()
    if match:
        viewer = db.get(User, user_id)
        other_id = _partner(match, user_id)
        if _conversation_profile(db, viewer, other_id, get_blocked_user_ids(db, user_id)):
            return match
    raise HTTPException(status_code=404, detail="Conversation unavailable.")


def _conversation_profile(db: Session, viewer: User, other_id: int, blocked: set[int]) -> Profile | None:
    if other_id in blocked:
        return None
    return _eligible_chat_profile(viewer, db.get(User, other_id))


def _eligible_chat_profile(viewer: User, other: User | None) -> Profile | None:
    if (
        viewer.profile and viewer.profile.onboarding_completed
        and other and other.campus_id == viewer.campus_id and other.is_active and other.is_verified
        and not other.is_suspended and calculate_age(other.birth_date) >= 18
        and other.profile and other.profile.onboarding_completed
    ):
        return other.profile
    return None


def _partner(match: Match, user_id: int) -> int:
    return match.user2_id if match.user1_id == user_id else match.user1_id


def _chat_write(db: Session) -> None:
    if db.get_bind().dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")


@router.get("", response_model=list[MatchOut])
def list_matches(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> list[MatchOut]:
    blocked = get_blocked_user_ids(db, current_user.id)
    matches = db.query(Match).filter(
        Match.is_active.is_(True), or_(Match.user1_id == current_user.id, Match.user2_id == current_user.id),
    ).order_by(Match.created_at.desc(), Match.id.desc()).all()
    partner_ids = {_partner(match, current_user.id) for match in matches} - blocked
    if not partner_ids:
        return []
    partners = db.query(User).options(selectinload(User.profile)).filter(User.id.in_(partner_ids)).all()
    eligible = {partner.id: profile for partner in partners if (profile := _eligible_chat_profile(current_user, partner))}
    available = [(match, eligible[_partner(match, current_user.id)]) for match in matches
                 if _partner(match, current_user.id) in eligible]
    if not available:
        return []

    activity = db.query(
        Message.match_id.label("match_id"), func.max(Message.id).label("last_id"),
        func.sum(case((and_(Message.sender_id != current_user.id, Message.is_read.is_(False)), 1), else_=0)).label("unread"),
    ).filter(Message.match_id.in_([match.id for match, _ in available])).group_by(Message.match_id).subquery()
    summaries = {
        match_id: (message, unread) for match_id, message, unread in
        db.query(activity.c.match_id, Message, activity.c.unread).join(Message, Message.id == activity.c.last_id)
    }
    incognito = {profile.user_id for _, profile in available if profile.is_incognito and not profile.is_paused}
    visible_incognito = set()
    if incognito and not current_user.profile.is_paused:
        visible_incognito = {sender for (sender,) in db.query(Swipe.from_user_id).filter(
            Swipe.from_user_id.in_(incognito), Swipe.to_user_id == current_user.id,
            Swipe.action.in_(("like", "super_note")),
        )}
    result = []
    mine = normalize(public_attributes(current_user.profile).get('hobbies', []))
    for match, other in available:
        last, unread = summaries.get(match.id, (None, 0))
        shared = [value for value in public_attributes(other).get('hobbies', []) if value.strip().casefold() in mine]
        music = []
        if not current_user.profile.is_paused and not other.is_paused and (
            not other.is_incognito or other.user_id in visible_incognito
        ):
            music = list(dict.fromkeys(item for _, item in shared_music_taste(current_user.profile, other)))
        result.append(MatchOut(
            id=match.id, origin=match.origin, compatibility_score=match.compatibility_score,
            created_at=match.created_at, other_user=serialize_preview(other),
            last_message=last.content if last else None, last_message_at=last.created_at if last else None,
            unread_count=unread, shared_interests=shared, shared_music=music,
        ))
    return sorted(result, key=lambda row: row.last_message_at or row.created_at, reverse=True)


@router.delete("/{match_id}", status_code=204)
async def unmatch(
    match_id: int, current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db),
) -> None:
    _chat_write(db)
    match = _get_user_match(db, match_id, current_user.id)
    other_id = _partner(match, current_user.id)
    match.is_active = False
    db.commit()
    await ws_manager.send_to_user(other_id, "conversations_changed", {})


def _message_out(message: Message, viewer: User, partner: Profile) -> MessageOut:
    mine = message.sender_id == viewer.id
    return MessageOut(
        id=message.id, match_id=message.match_id, sender_id=message.sender_id,
        client_id=message.client_id if mine else None, content=message.content,
        message_type=message.message_type, created_at=message.created_at,
        is_read=mine and message.receipt_shared and viewer.profile.show_read_receipts and partner.show_read_receipts,
    )


@router.get("/{match_id}/messages", response_model=list[MessageOut])
def get_messages(
    match_id: int, before_id: int | None = Query(default=None, gt=0, le=2**63 - 1),
    limit: int = Query(default=40, ge=1, le=100),
    current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db),
) -> list[MessageOut]:
    match = _get_user_match(db, match_id, current_user.id)
    partner = db.get(User, _partner(match, current_user.id)).profile
    query = db.query(Message).filter(Message.match_id == match.id)
    if before_id is not None:
        query = query.filter(Message.id < before_id)
    return [_message_out(message, current_user, partner)
            for message in reversed(query.order_by(Message.id.desc()).limit(limit).all())]


@router.post("/{match_id}/read/{message_id}", status_code=204)
async def mark_read(
    match_id: int, message_id: int,
    current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db),
) -> None:
    _chat_write(db)
    match = _get_user_match(db, match_id, current_user.id)
    other_id = _partner(match, current_user.id)
    if not db.query(Message.id).filter_by(id=message_id, match_id=match.id).first():
        raise HTTPException(status_code=404, detail="Message unavailable.")
    share = current_user.profile.show_read_receipts and db.get(User, other_id).profile.show_read_receipts
    updated = db.query(Message).filter(
        Message.match_id == match.id, Message.sender_id == other_id, Message.id <= message_id,
        Message.is_read.is_(False),
    ).update({Message.is_read: True, Message.receipt_shared: share})
    db.commit()
    if updated and share:
        await ws_manager.send_to_user(other_id, "conversation_updated", {"match_id": match_id})
    if updated:
        await ws_manager.send_to_user(current_user.id, "conversations_changed", {})


@router.post("/{match_id}/messages", response_model=MessageOut, status_code=201)
async def send_message(
    match_id: int, payload: MessageCreate,
    current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db),
) -> MessageOut:
    _chat_write(db)
    match = _get_user_match(db, match_id, current_user.id)
    other_id = _partner(match, current_user.id)
    partner = db.get(User, other_id).profile
    content = payload.content.strip()
    client_id = str(payload.client_id) if payload.client_id else None
    if client_id:
        existing = db.query(Message).filter_by(match_id=match.id, sender_id=current_user.id, client_id=client_id).first()
        if existing:
            if existing.content != content or existing.message_type != payload.message_type:
                raise HTTPException(status_code=409, detail="This send ID was already used.")
            return _message_out(existing, current_user, partner)
    ok, error = check_text_safety(content)
    if not content or not ok:
        raise HTTPException(status_code=400, detail=error or "Write a message first.")
    check_rate_limit(db, f"chat:{current_user.id}", max_requests=30, commit=False)
    message = Message(match_id=match.id, sender_id=current_user.id, content=content,
                      message_type=payload.message_type, client_id=client_id)
    notification = Notification(user_id=other_id, type="message", title="New AfterClass message",
                                body="Open Chats to read it.", link=f"/chat/{match.id}")
    db.add(message)
    notification = add_notification(db, notification)
    db.flush()
    result = _message_out(message, current_user, partner)
    db.commit()
    await ws_manager.send_to_user(other_id, "conversation_updated", {"match_id": match_id})
    await ws_manager.send_to_user(current_user.id, "conversation_updated", {"match_id": match_id})
    if notification:
        await push_notification(notification)
    return result
