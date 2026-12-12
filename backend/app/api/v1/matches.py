from datetime import timedelta
import json
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.security.utils import get_authorization_scheme_param
from sqlalchemy import and_, case, func
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.database import get_db
from app.matching.engine import shared_music_taste
from app.services.features import availability, require
from app.matching.preferences import normalize, public_attributes
from app.models import Match, Message, Notification, Report, Swipe, User
from app.models.chat import ChatPreferences, ChatReportEvidence, ChatVoice, ConversationSettings, HiddenMessage, MessageReaction
from app.models.experiences import MusicShare
from app.models.games import Game
from app.models.moments import Moment, MomentReply
from app.moderation.guardrails import check_text_safety
from app.schemas import MatchOut, MessageCreate, MessageOut
from app.schemas.chat import ChatPreferencesDraft, ConversationUpdate, MessageEdit, ReactionUpdate
from app.schemas.schemas import ReportDetails
from app.security.deps import authenticate_access_token, get_current_verified_user
from app.security.rate_limit import check_rate_limit
from app.services.chat import (
    aware, can_edit, can_withdraw, chat_enabled, chat_starters, eligible_matches, is_hidden, message_outputs, message_preview,
    private_intro, schedule_reminder, send_digest, settings_output, stored_voice_bytes, utcnow, visible_message,
)
from app.services.chat import chat_write as _chat_write
from app.services.chat import get_user_match as _get_user_match
from app.services.chat import partner_id as _partner
from app.services.games import Conversation, delete_game_notices, end_games
from app.services.experiences import close_match_experiences, signal_experiences
from app.services.moment_lifecycle import conversation_alert_allowed, moment_notice, signals as moment_signals
from app.services.moments import read_snapshot, require_reply
from app.services.notifications import add_notification, push_notification
from app.services.music_shares import share_outputs, share_record, share_signature
from app.services.profile_voice import voice_duration_ms
from app.utils.profile_helpers import serialize_preview
from app.websocket.manager import ws_manager

router = APIRouter(prefix="/matches", tags=["matches"])
MessageID = Annotated[int, Path(gt=0, le=2**63 - 1)]


def _available(viewer: User) -> None:
    if not chat_enabled(viewer):
        raise HTTPException(403, "Complete your verified campus profile first.")


def _safe_text(content: str, *, minimum: int = 1) -> str:
    content = content.strip()
    ok, error = check_text_safety(content)
    if len(content) < minimum or not ok:
        raise HTTPException(400, detail=error or "Please enter a little more text.")
    return content


def _summary_rows(db: Session, viewer: User, matches: list[Match]) -> list[MatchOut]:
    flags = availability(db, viewer.campus_id)
    if not matches:
        return []
    partner_ids = [_partner(match, viewer.id) for match in matches]
    partners = {user.id: user.profile for user in db.query(User).options(selectinload(User.profile)).filter(
        User.id.in_(partner_ids),
    )}
    match_ids = [match.id for match in matches]
    state = {row.match_id: row for row in db.query(ConversationSettings).filter(
        ConversationSettings.match_id.in_(match_ids), ConversationSettings.user_id == viewer.id,
    )}
    activity = db.query(
        Message.match_id.label("match_id"), func.max(Message.id).label("last_id"),
        func.sum(case((and_(Message.sender_id != viewer.id, Message.is_read.is_(False),
                           Message.withdrawn_at.is_(None)), 1), else_=0)).label("unread"),
    ).filter(Message.match_id.in_(match_ids), ~is_hidden(viewer.id)).group_by(Message.match_id).subquery()
    summaries = {
        match_id: (message, unread) for match_id, message, unread in
        db.query(activity.c.match_id, Message, activity.c.unread).join(Message, Message.id == activity.c.last_id)
    }
    incognito = {p.user_id for p in partners.values() if p.is_incognito and not p.is_paused}
    visible_incognito = set()
    if incognito and not viewer.profile.is_paused:
        visible_incognito = {sender for (sender,) in db.query(Swipe.from_user_id).filter(
            Swipe.from_user_id.in_(incognito), Swipe.to_user_id == viewer.id,
            Swipe.action.in_(("like", "super_note")),
        )}
    result = []
    mine = normalize(public_attributes(viewer.profile).get("hobbies", []))
    for match in matches:
        other = partners[_partner(match, viewer.id)]
        last, unread = summaries.get(match.id, (None, 0))
        visible = not (viewer.profile.is_paused or other.is_paused) and (
            not other.is_incognito or other.user_id in visible_incognito
        )
        shared = [value for value in public_attributes(other).get("hobbies", [])
                  if visible and value.strip().casefold() in mine]
        music = (list(dict.fromkeys(item for _, item in shared_music_taste(viewer.profile, other)))
                 if visible and flags["music_chemistry"] else [])
        result.append(MatchOut(
            id=match.id, origin=match.origin, compatibility_score=match.compatibility_score,
            created_at=match.created_at, other_user=serialize_preview(other),
            last_message=message_preview(last) if last else None, last_message_at=last.created_at if last else None,
            unread_count=unread, shared_interests=shared, shared_music=music, **settings_output(state.get(match.id)),
        ))
    return sorted(result, key=lambda row: row.last_message_at or row.created_at, reverse=True)


@router.get("", response_model=list[MatchOut])
def list_matches(
    before_id: int | None = Query(default=None, gt=0, le=2**63 - 1), limit: int = Query(default=100, ge=1, le=100),
    current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db),
) -> list[MatchOut]:
    if not chat_enabled(current_user):
        return []
    query = eligible_matches(db, current_user)
    if before_id is not None:
        query = query.filter(Match.id < before_id)
    return _summary_rows(db, current_user, query.order_by(Match.id.desc()).limit(limit).all())


@router.get("/preferences")
def get_chat_preferences(current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    _available(current_user)
    return private_intro(db.get(ChatPreferences, current_user.id))


@router.put("/preferences")
def save_chat_preferences(payload: ChatPreferencesDraft, current_user: User = Depends(get_current_verified_user),
                          db: Session = Depends(get_db)):
    _chat_write(db)
    _available(current_user)
    check_rate_limit(db, f"chat-preferences:{current_user.id}", max_requests=20, commit=False)
    row = db.get(ChatPreferences, current_user.id) or ChatPreferences(user_id=current_user.id)
    old_moves = {(move["category"], move["question"]): move["id"] for move in row.opening_moves or []}
    moves = []
    for draft in payload.opening_moves:
        question = _safe_text(draft.question, minimum=5)
        if any(move["question"].casefold() == question.casefold() for move in moves):
            raise HTTPException(422, "Choose different opening questions.")
        moves.append({"category": draft.category, "question": question,
                      "id": old_moves.get((draft.category, question)) or str(uuid4())})
    row.opening_moves = moves
    row.match_note = _safe_text(payload.match_note) if payload.match_note and payload.match_note.strip() else None
    db.add(row)
    result = private_intro(row)
    db.commit()
    return result


@router.get("/search", response_model=list[MessageOut])
def search_conversations(
    q: str = Query(min_length=2, max_length=100), match_id: int | None = Query(default=None, gt=0, le=2**63 - 1),
    before_id: int | None = Query(default=None, gt=0, le=2**63 - 1), limit: int = Query(default=30, ge=1, le=50),
    current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db),
):
    _available(current_user)
    query = eligible_matches(db, current_user)
    if match_id is not None:
        _get_user_match(db, match_id, current_user.id)
        query = query.filter(Match.id == match_id)
    term = q.strip()
    if len(term) < 2:
        return []
    messages = db.query(Message).filter(
        Message.match_id.in_(query.with_entities(Match.id)), Message.withdrawn_at.is_(None),
        Message.message_type.in_(("text", "icebreaker")), ~is_hidden(current_user.id),
        Message.content.icontains(term, autoescape=True),
    )
    if before_id is not None:
        messages = messages.filter(Message.id < before_id)
    # Search only needs a snippet. Opening questions, quotes, and receipts stay in the thread.
    return [MessageOut(id=row.id, match_id=row.match_id, sender_id=row.sender_id,
                       content=row.content[:120], message_type=row.message_type, created_at=row.created_at,
                       is_read=False) for row in messages.order_by(Message.id.desc()).limit(limit)]


@router.get("/{match_id}/summary", response_model=MatchOut)
def get_summary(match_id: int, current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    return _summary_rows(db, current_user, [_get_user_match(db, match_id, current_user.id)])[0]


@router.get("/{match_id}/context")
def get_context(match_id: int, current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    match = _get_user_match(db, match_id, current_user.id)
    peer = db.get(User, _partner(match, current_user.id))
    return {
        "mine": private_intro(db.get(ChatPreferences, current_user.id)),
        "other": private_intro(db.get(ChatPreferences, peer.id)),
        "starters": chat_starters(db, current_user, peer.profile),
    }


@router.patch("/{match_id}/settings")
async def update_settings(match_id: int, payload: ConversationUpdate,
                          current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    _chat_write(db)
    match = _get_user_match(db, match_id, current_user.id)
    check_rate_limit(db, f"chat-state:{current_user.id}", max_requests=60, commit=False)
    state = db.get(ConversationSettings, (match.id, current_user.id)) or ConversationSettings(
        match_id=match.id, user_id=current_user.id,
    )
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is not None or key == "reminder_hours":
            setattr(state, key, value)
    if state.muted or state.archived or not state.reminder_hours:
        state.reminder_due_at = None
    elif "reminder_hours" in payload.model_fields_set or payload.muted is False or payload.archived is False:
        state.reminder_due_at = utcnow() + timedelta(hours=state.reminder_hours)
    if state.muted or state.archived or "reminder_hours" in payload.model_fields_set:
        _clear_reminders(db, match.id, current_user.id)
    if state.muted or state.archived:
        delete_game_notices(db, db.query(Game.seq).filter_by(match_id=match.id).statement, current_user.id)
    db.add(state)
    result = settings_output(state)
    db.commit()
    await ws_manager.send_to_user(current_user.id, "conversations_changed", {})
    await ws_manager.send_to_user(current_user.id, "notification", {})
    return result


def _clear_reminders(db: Session, match_id: int, user_id: int | None = None):
    query = db.query(Notification).filter_by(link=f"/chat/{match_id}", type="conversation_reminder")
    if user_id is not None:
        query = query.filter_by(user_id=user_id)
    query.delete(synchronize_session=False)


@router.delete("/{match_id}/reminder", status_code=204)
async def dismiss_reminder(match_id: int, current_user: User = Depends(get_current_verified_user),
                           db: Session = Depends(get_db)):
    _chat_write(db)
    match = _get_user_match(db, match_id, current_user.id)
    state = db.get(ConversationSettings, (match.id, current_user.id))
    if state:
        state.reminder_due_at = None
    _clear_reminders(db, match.id, current_user.id)
    db.commit()
    await ws_manager.send_to_user(current_user.id, "notification", {})


@router.delete("/{match_id}", status_code=204)
async def unmatch(match_id: int, current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    _chat_write(db)
    match = _get_user_match(db, match_id, current_user.id)
    users = (match.user1_id, match.user2_id)
    match.is_active = False
    _clear_reminders(db, match.id)
    end_games(db, Game.match_id == match.id, utcnow())
    close_match_experiences(db, match.id, utcnow())
    db.commit()
    await moment_signals(set(users), revoke=True)
    for user_id in users:
        await ws_manager.send_to_user(user_id, "conversation_closed", {"match_id": match_id})
        await ws_manager.send_to_user(user_id, "notification", {})
    await signal_experiences(set(users), revoke=True)


@router.get("/{match_id}/messages", response_model=list[MessageOut])
def get_messages(
    match_id: int, before_id: int | None = Query(default=None, gt=0, le=2**63 - 1),
    limit: int = Query(default=40, ge=1, le=100),
    current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db),
) -> list[MessageOut]:
    read_snapshot(db)
    match = _get_user_match(db, match_id, current_user.id)
    partner = db.get(User, _partner(match, current_user.id)).profile
    query = db.query(Message).filter(Message.match_id == match.id, ~is_hidden(current_user.id))
    if before_id is not None:
        query = query.filter(Message.id < before_id)
    return message_outputs(db, list(reversed(query.order_by(Message.id.desc()).limit(limit).all())), current_user, partner)


@router.get("/{match_id}/messages/{message_id}", response_model=MessageOut)
def get_message(match_id: int, message_id: int, current_user: User = Depends(get_current_verified_user),
                db: Session = Depends(get_db)):
    read_snapshot(db)
    match = _get_user_match(db, match_id, current_user.id)
    message = visible_message(db, match.id, message_id, current_user.id)
    partner = db.get(User, _partner(match, current_user.id)).profile
    return message_outputs(db, [message], current_user, partner)[0]


@router.post("/{match_id}/read/{message_id}", status_code=204)
async def mark_read(match_id: int, message_id: int, current_user: User = Depends(get_current_verified_user),
                    db: Session = Depends(get_db)):
    _chat_write(db)
    match = _get_user_match(db, match_id, current_user.id)
    other_id = _partner(match, current_user.id)
    visible_message(db, match.id, message_id, current_user.id)
    share = current_user.profile.show_read_receipts and db.get(User, other_id).profile.show_read_receipts
    updated = db.query(Message).filter(
        Message.match_id == match.id, Message.sender_id == other_id, Message.id <= message_id,
        Message.is_read.is_(False), Message.withdrawn_at.is_(None), ~is_hidden(current_user.id),
    ).update({Message.is_read: True, Message.receipt_shared: share})
    state = db.get(ConversationSettings, (match.id, current_user.id))
    changed = bool(state and state.marked_unread)
    if changed:
        state.marked_unread = False
    db.commit()
    if updated and share:
        await _conversation_hint(db, match_id, other_id)
    if updated or changed:
        await ws_manager.send_to_user(current_user.id, "conversations_changed", {})


async def _conversation_hint(db: Session, match_id: int, *recipients: int,
                             removed: int | None = None, hidden: bool = False) -> None:
    for user_id in recipients:
        try:
            _get_user_match(db, match_id, user_id)
        except HTTPException:
            continue
        finally:
            db.rollback()
        if removed:
            await ws_manager.send_to_user(user_id, "message_visibility_changed",
                                          {"match_id": match_id, "message_id": removed, "hidden": hidden})
        else:
            await ws_manager.send_to_user(user_id, "conversation_updated", {"match_id": match_id})


def _prior_send(db: Session, match: Match, viewer: User, client_id: str | None, signature: str,
                content: str, message_type: str) -> Message | None:
    if not client_id:
        return None
    existing = db.query(Message).filter_by(match_id=match.id, sender_id=viewer.id, client_id=client_id).first()
    if existing:
        visible_message(db, match.id, existing.id, viewer.id)
        if not existing.withdrawn_at:
            same = existing.send_digest == signature if existing.send_digest else (
                existing.content == content and existing.message_type == message_type
            )
            if not same:
                raise HTTPException(409, "This send ID was already used.")
    return existing


def _reply_target(db: Session, match: Match, user: User, reply_to: int | None) -> None:
    if reply_to and visible_message(db, match.id, reply_to, user.id).withdrawn_at:
        raise HTTPException(404, "Message unavailable.")


def _opening_question(db: Session, match: Match, opening_id: str | None) -> str | None:
    if not opening_id:
        return None
    for row in db.query(ChatPreferences).filter(ChatPreferences.user_id.in_((match.user1_id, match.user2_id))):
        for move in row.opening_moves:
            if move["id"] == opening_id:
                return move["question"]
    raise HTTPException(404, "That opening question is no longer available.")


async def _commit_send(db: Session, match: Match, message: Message, viewer: User,
                       voice: tuple[bytes, int] | None = None, *, moment: Moment | None = None,
                       music: MusicShare | None = None):
    user_id, match_id = viewer.id, match.id
    peer_id = _partner(match, user_id)
    partner = db.get(User, peer_id)
    check_rate_limit(db, f"chat:{user_id}", max_requests=30, commit=False)
    db.add(message)
    db.flush()
    if voice:
        audio, duration = voice
        db.add(ChatVoice(message_id=message.id, sender_id=user_id, audio=audio, duration_ms=duration,
                         byte_count=len(audio), expires_at=utcnow() + timedelta(days=settings.CHAT_VOICE_RETENTION_DAYS)))
        db.flush()
    state = db.get(ConversationSettings, (match_id, peer_id))
    notice = None
    if moment:
        db.add(MomentReply(message_id=message.id, moment_id=moment.id))
        db.flush()
    if music:
        music.message_id = message.id
        db.add(music)
        db.flush()
    if not state or not (state.muted or state.archived):
        if not moment:
            notice = add_notification(db, Notification(user_id=peer_id, type="message", title="New AfterClass message",
                                      body="Open Chats to read it.", link=f"/chat/{match_id}", chat_message_id=message.id))
        elif conversation_alert_allowed(db, partner, user_id, match_id):
            notice = moment_notice(db, moment, partner, user_id, "reply", "A connection replied to your Moment",
                                   link=f"/chat/{match_id}", message_id=message.id)
        schedule_reminder(db, match_id, peer_id)
    _clear_reminders(db, match_id)
    sender_state = db.get(ConversationSettings, (match_id, user_id))
    if sender_state:
        sender_state.reminder_due_at = None
    result = message_outputs(db, [message], viewer, partner.profile)[0]
    db.commit()
    await _conversation_hint(db, match_id, peer_id, user_id)
    if notice:
        await push_notification(notice)
    return result


@router.post("/{match_id}/messages", response_model=MessageOut, status_code=201)
async def send_message(match_id: int, payload: MessageCreate, current_user: User = Depends(get_current_verified_user),
                       db: Session = Depends(get_db)):
    _chat_write(db)
    if payload.moment_id:
        require(availability(db, current_user.campus_id), "campus_moments")
    if payload.music:
        flags = availability(db, current_user.campus_id)
        require(flags, "music_chemistry")
        if payload.music.playlist_id:
            require(flags, "playlists")
        if payload.music.aux_id:
            require(flags, "pass_the_aux")
    match = _get_user_match(db, match_id, current_user.id)
    content = payload.content.strip()
    client_id = str(payload.client_id) if payload.client_id else None
    opening_id = str(payload.opening_move_id) if payload.opening_move_id else None
    if payload.moment_id and (not client_id or opening_id or payload.reply_to_id or payload.message_type != "text"):
        raise HTTPException(422, "Send a Moment reply as its own message.")
    if payload.music and (not client_id or payload.moment_id or opening_id or payload.message_type != "text"):
        raise HTTPException(422, "Send music as its own message.")
    context = f"moment:{payload.moment_id}" if payload.moment_id else opening_id
    if payload.music:
        context = "music:" + share_signature(payload.music)
    signature = send_digest(content, payload.message_type, payload.reply_to_id, context)
    existing = _prior_send(db, match, current_user, client_id, signature, content, payload.message_type)
    if existing:
        partner = db.get(User, _partner(match, current_user.id)).profile
        return message_outputs(db, [existing], current_user, partner)[0]
    _reply_target(db, match, current_user, payload.reply_to_id)
    question = _opening_question(db, match, opening_id)
    moment = require_reply(db, payload.moment_id, current_user, _partner(match, current_user.id),
                           "match", match.id, utcnow()) if payload.moment_id else None
    music = share_record(db, payload.music, current_user.id, utcnow(),
                         context=Conversation(match.id, None, _partner(match, current_user.id))) if payload.music else None
    return await _commit_send(db, match, Message(
        match_id=match.id, sender_id=current_user.id, content=_safe_text(content),
        message_type=payload.message_type, client_id=client_id, send_digest=signature,
        reply_to_id=payload.reply_to_id, opening_question=question,
    ), current_user, moment=moment, music=music)


@router.post("/{match_id}/voice", response_model=MessageOut, status_code=201)
async def send_voice(
    match_id: int, request: Request, client_id: UUID,
    reply_to_id: int | None = Query(default=None, gt=0, le=2**63 - 1),
    current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db),
):
    viewer_id = current_user.id
    _get_user_match(db, match_id, viewer_id)
    db.rollback()
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "audio/wav":
        raise HTTPException(415, "Send a mono PCM WAV recording.")
    length = request.headers.get("content-length", "")
    if length.isdecimal() and int(length) > settings.CHAT_VOICE_MAX_BYTES:
        raise HTTPException(413, "Recording exceeds the audio size or duration limit.")
    buffer = bytearray()
    async for chunk in request.stream():
        if len(buffer) + len(chunk) > settings.CHAT_VOICE_MAX_BYTES:
            raise HTTPException(413, "Recording exceeds the audio size or duration limit.")
        buffer.extend(chunk)
    audio = bytes(buffer)
    duration = voice_duration_ms(audio, settings.CHAT_VOICE_MAX_BYTES, seconds=60)
    _chat_write(db)
    _, token = get_authorization_scheme_param(request.headers.get("authorization"))
    current_user = authenticate_access_token(token, db)
    match = _get_user_match(db, match_id, viewer_id)
    signature = send_digest(audio, "voice", reply_to_id)
    existing = _prior_send(db, match, current_user, str(client_id), signature, "", "voice")
    if existing:
        peer = db.get(User, _partner(match, viewer_id)).profile
        return message_outputs(db, [existing], current_user, peer)[0]
    _reply_target(db, match, current_user, reply_to_id)
    now = utcnow()
    db.query(ChatVoice).filter(ChatVoice.sender_id == viewer_id, ChatVoice.expires_at <= now).delete()
    total = stored_voice_bytes(db, viewer_id, now)
    if total + len(audio) > settings.CHAT_VOICE_TOTAL_BYTES:
        raise HTTPException(413, "Your stored voice messages have reached their limit.")
    check_rate_limit(db, f"chat-voice:{viewer_id}", max_requests=settings.CHAT_VOICE_UPLOADS_PER_HOUR,
                     window_seconds=3600, commit=False)
    return await _commit_send(db, match, Message(
        match_id=match.id, sender_id=viewer_id, content="", message_type="voice", client_id=str(client_id),
        reply_to_id=reply_to_id, send_digest=signature,
    ), current_user, (audio, duration))


@router.patch("/{match_id}/messages/{message_id}", response_model=MessageOut)
async def edit_message(match_id: int, message_id: int, payload: MessageEdit,
                       current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    _chat_write(db)
    match = _get_user_match(db, match_id, current_user.id)
    message = visible_message(db, match.id, message_id, current_user.id)
    now = utcnow()
    if message.sender_id != current_user.id or message.withdrawn_at:
        raise HTTPException(404, "Message unavailable.")
    if not can_edit(message, now):
        raise HTTPException(409, "This message can no longer be edited.")
    check_rate_limit(db, f"chat-edit:{current_user.id}", max_requests=30, commit=False)
    content = _safe_text(payload.content)
    if message.content != content:
        message.content, message.edited_at = content, now
    peer_id = _partner(match, current_user.id)
    result = message_outputs(db, [message], current_user, db.get(User, peer_id).profile)[0]
    db.commit()
    await _conversation_hint(db, match_id, peer_id, result.sender_id)
    return result


@router.put("/{match_id}/messages/{message_id}/reaction", response_model=MessageOut)
async def react_to_message(match_id: int, message_id: int, payload: ReactionUpdate,
                           current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    _chat_write(db)
    user_id = current_user.id
    match = _get_user_match(db, match_id, user_id)
    message = visible_message(db, match.id, message_id, user_id)
    if message.withdrawn_at:
        raise HTTPException(404, "Message unavailable.")
    check_rate_limit(db, f"chat-reactions:{user_id}", max_requests=90, commit=False)
    reaction = db.get(MessageReaction, (message.id, user_id))
    if payload.emoji:
        if reaction:
            reaction.emoji = payload.emoji
        else:
            db.add(MessageReaction(message_id=message.id, user_id=user_id, emoji=payload.emoji))
    elif reaction:
        db.delete(reaction)
    db.flush()
    peer_id = _partner(match, user_id)
    result = message_outputs(db, [message], current_user, db.get(User, peer_id).profile)[0]
    db.commit()
    await _conversation_hint(db, match_id, peer_id, user_id)
    return result


@router.delete("/{match_id}/messages/{message_id}", status_code=204)
async def delete_message(match_id: int, message_id: MessageID, everyone: bool = False,
                         current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    _chat_write(db)
    user_id = current_user.id
    match = _get_user_match(db, match_id, user_id)
    if not everyone and db.get(HiddenMessage, (message_id, user_id)):
        # The ordinary lookup below would hide the row. A repeat delete still checks its conversation.
        if db.query(Message.id).filter_by(id=message_id, match_id=match.id).first():
            return
    message = visible_message(db, match.id, message_id, user_id)
    peer_id = _partner(match, user_id)
    if everyone and message.sender_id != user_id:
        raise HTTPException(404, "Message unavailable.")
    if everyone and message.withdrawn_at:
        return
    if everyone and not can_withdraw(message, utcnow()):
        raise HTTPException(409, "This message can no longer be withdrawn.")
    check_rate_limit(db, f"chat-delete:{user_id}", max_requests=60, commit=False)
    notices = db.query(Notification).filter_by(chat_message_id=message.id)
    if everyone:
        message.withdrawn_at = utcnow()
        message.content = ""
        message.opening_question = message.reply_to_id = message.send_digest = None
        message.profile_context_json = None
        db.query(ChatVoice).filter_by(message_id=message.id).delete()
        db.query(MusicShare).filter_by(message_id=message.id).update(
            {"content": None, "playlist_id": None, "game_seq": None, "expires_at": utcnow()},
        )
        db.query(MessageReaction).filter_by(message_id=message.id).delete()
        notices.delete()
        _clear_reminders(db, match.id)
    else:
        db.add(HiddenMessage(message_id=message.id, user_id=user_id))
        db.query(MessageReaction).filter_by(message_id=message.id, user_id=user_id).delete()
        notices.filter_by(user_id=user_id).delete()
        _clear_reminders(db, match.id, user_id)
    db.commit()
    await _conversation_hint(db, match_id, user_id, removed=message_id, hidden=not everyone)
    await _conversation_hint(db, match_id, peer_id, removed=message_id if everyone else None)
    await ws_manager.send_to_user(user_id, "notification", {})
    if everyone:
        await ws_manager.send_to_user(peer_id, "notification", {})


@router.post("/{match_id}/messages/{message_id}/report", status_code=201)
def report_message(match_id: int, message_id: int, payload: ReportDetails,
                   current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    _chat_write(db)
    match = _get_user_match(db, match_id, current_user.id)
    message = visible_message(db, match.id, message_id, current_user.id)
    if message.withdrawn_at or message.sender_id == current_user.id:
        raise HTTPException(404, "Message unavailable.")
    if db.query(Report.id).filter_by(chat_message_id=message.id, reporter_id=current_user.id).first():
        return {"ok": True}
    check_rate_limit(db, f"chat-report:{current_user.id}", max_requests=10, window_seconds=3600, commit=False)
    voice = db.get(ChatVoice, message.id) if message.message_type == "voice" else None
    if voice and aware(voice.expires_at) <= utcnow():
        voice = None
    now = utcnow()
    db.query(ChatReportEvidence).filter(
        ChatReportEvidence.reporter_id == current_user.id, ChatReportEvidence.expires_at <= now,
    ).delete()
    total = db.query(func.sum(ChatReportEvidence.byte_count)).filter_by(reporter_id=current_user.id).scalar() or 0
    retain_audio = bool(voice and total + voice.byte_count <= settings.CHAT_VOICE_TOTAL_BYTES)
    report = Report(reporter_id=current_user.id, reported_user_id=message.sender_id, category=payload.category,
                    details=payload.details, status="pending", chat_message_id=message.id)
    db.add(report)
    db.flush()
    music = share_outputs(db, [message.id], current_user.id, now, match_id=match.id).get(message.id)
    evidence_text = message.content
    if music and music["kind"] != "unavailable":
        evidence_text += "\n" + json.dumps(music, ensure_ascii=False, default=str)
    db.add(ChatReportEvidence(
        report_id=report.id, reporter_id=current_user.id, text=evidence_text or None,
        audio=voice.audio if retain_audio else None, byte_count=voice.byte_count if retain_audio else 0,
        expires_at=now + timedelta(days=settings.CHAT_REPORT_RETENTION_DAYS),
    ))
    db.commit()
    return {"ok": True, "recording_retained": retain_audio}
