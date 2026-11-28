from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Match, Message, Profile, User
from app.moderation.guardrails import check_text_safety
from app.schemas import MatchOut, MessageCreate, MessageOut
from app.security.deps import get_current_verified_user
from app.services.notifications import create_and_push_notification
from app.utils.profile_helpers import calculate_age, get_blocked_user_ids, serialize_preview
from app.websocket.manager import ws_manager

router = APIRouter(prefix="/matches", tags=["matches"])


def _get_user_match(db: Session, match_id: int, user_id: int) -> Match:
    match = (
        db.query(Match)
        .filter(
            Match.id == match_id,
            Match.is_active == True,  # noqa: E712
            or_(Match.user1_id == user_id, Match.user2_id == user_id),
        )
        .first()
    )
    if match:
        viewer = db.get(User, user_id)
        other_id = match.user2_id if match.user1_id == user_id else match.user1_id
        if _conversation_profile(db, viewer, other_id, get_blocked_user_ids(db, user_id)) is None:
            match = None
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found.")
    return match


def _conversation_profile(db: Session, viewer: User, other_id: int, blocked: set[int]) -> Profile | None:
    if other_id in blocked:
        return None
    other = db.get(User, other_id)
    if (
        other and other.campus_id == viewer.campus_id and other.is_active and other.is_verified
        and not other.is_suspended and calculate_age(other.birth_date) >= 18
        and other.profile and other.profile.onboarding_completed
    ):
        return other.profile
    return None


@router.get("", response_model=list[MatchOut])
def list_matches(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> list[MatchOut]:
    blocked = get_blocked_user_ids(db, current_user.id)
    matches = (
        db.query(Match)
        .filter(
            Match.is_active == True,  # noqa: E712
            or_(Match.user1_id == current_user.id, Match.user2_id == current_user.id),
        )
        .order_by(Match.created_at.desc())
        .all()
    )

    result: list[MatchOut] = []
    for m in matches:
        other_id = m.user2_id if m.user1_id == current_user.id else m.user1_id
        other_profile = _conversation_profile(db, current_user, other_id, blocked)
        if not other_profile:
            continue
        last_msg = (
            db.query(Message)
            .filter(Message.match_id == m.id)
            .order_by(Message.created_at.desc())
            .first()
        )
        unread = (
            db.query(Message)
            .filter(
                Message.match_id == m.id,
                Message.sender_id != current_user.id,
                Message.is_read == False,  # noqa: E712
            )
            .count()
        )
        result.append(
            MatchOut(
                id=m.id,
                origin=m.origin,
                compatibility_score=m.compatibility_score,
                created_at=m.created_at,
                other_user=serialize_preview(other_profile),
                last_message=last_msg.content if last_msg else None,
                last_message_at=last_msg.created_at if last_msg else None,
                unread_count=unread,
            )
        )
    result.sort(key=lambda x: x.last_message_at or x.created_at, reverse=True)
    return result


@router.delete("/{match_id}", status_code=status.HTTP_204_NO_CONTENT)
def unmatch(
    match_id: int,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> None:
    match = _get_user_match(db, match_id, current_user.id)
    match.is_active = False
    db.commit()


@router.get("/{match_id}/messages", response_model=list[MessageOut])
def get_messages(
    match_id: int,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> list[Message]:
    _get_user_match(db, match_id, current_user.id)
    msgs = (
        db.query(Message)
        .filter(Message.match_id == match_id)
        .order_by(Message.created_at.asc())
        .all()
    )
    updated = False
    for msg in msgs:
        if msg.sender_id != current_user.id and not msg.is_read:
            msg.is_read = True
            updated = True
    if updated:
        db.commit()
    return msgs


@router.post("/{match_id}/messages", response_model=MessageOut, status_code=status.HTTP_201_CREATED)
async def send_message(
    match_id: int,
    payload: MessageCreate,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> Message:
    match = _get_user_match(db, match_id, current_user.id)
    other_id = match.user2_id if match.user1_id == current_user.id else match.user1_id

    if other_id in get_blocked_user_ids(db, current_user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot message this user.")

    ok, err = check_text_safety(payload.content)
    if not ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)

    msg = Message(
        match_id=match_id,
        sender_id=current_user.id,
        content=payload.content.strip(),
        message_type=payload.message_type,
        is_read=False,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)

    msg_payload = {
        "id": msg.id,
        "match_id": msg.match_id,
        "sender_id": msg.sender_id,
        "content": msg.content,
        "message_type": msg.message_type,
        "is_read": msg.is_read,
        "created_at": msg.created_at.isoformat(),
    }
    await ws_manager.send_to_user(other_id, "new_message", msg_payload)
    await create_and_push_notification(
        db,
        other_id,
        "message",
        f"New message from {current_user.profile.display_name}",
        msg.content[:90],
        f"/chat/{match.id}",
    )
    return msg
