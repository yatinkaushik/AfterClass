from datetime import datetime, timedelta, timezone
from hashlib import sha256
from hmac import digest
import json

from fastapi import HTTPException
from sqlalchemy import and_, case, delete, exists, func, or_, tuple_
from sqlalchemy.orm import Session, aliased, selectinload

from app.core.config import settings
from app.matching.engine import shared_music_taste
from app.matching.preferences import normalize, public_attributes
from app.models import Block, Match, Message, Notification, Profile, Swipe, User
from app.models.campus_hub import CampusEvent, EventInterest
from app.models.chat import ChatPreferences, ChatReportEvidence, ChatVoice, ConversationSettings, HiddenMessage, MessageReaction
from app.models.double_dates import GroupVoice
from app.schemas.schemas import MessageOut, MessageQuote
from app.services.campus_engagement import campus_timezone, daily_window, shared_answer
from app.services.campus_hub import agrees, pair_allowed, visible as campus_visible
from app.services.notifications import preferences
from app.utils.profile_helpers import calculate_age


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def stored_voice_bytes(db: Session, user_id: int, now: datetime) -> int:
    romantic = db.query(func.sum(ChatVoice.byte_count)).filter(
        ChatVoice.sender_id == user_id, ChatVoice.expires_at > now,
    ).scalar() or 0
    groups = db.query(func.sum(GroupVoice.byte_count)).filter(
        GroupVoice.uploader_id == user_id, GroupVoice.expires_at > now,
    ).scalar() or 0
    return romantic + groups


def aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def chat_write(db: Session) -> None:
    if db.get_bind().dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        db.expire_all()


def chat_enabled(user: User | None) -> bool:
    return bool(user and user.is_active and user.is_verified and not user.is_suspended
                and user.age_verified_18_plus and calculate_age(user.birth_date) >= 18
                and user.campus.is_active and user.profile and user.profile.onboarding_completed)


def partner_id(match: Match, user_id: int) -> int:
    return match.user2_id if match.user1_id == user_id else match.user1_id


def eligible_matches(db: Session, viewer: User):
    peer = aliased(User)
    today = utcnow().date()
    cutoff = today.replace(year=today.year - 18, day=28 if today.month == 2 and today.day == 29 else today.day)
    blocked = exists().where(or_(
        and_(Block.blocker_id == viewer.id, Block.blocked_id == peer.id),
        and_(Block.blocked_id == viewer.id, Block.blocker_id == peer.id),
    ))
    return db.query(Match).join(peer, peer.id == case(
        (Match.user1_id == viewer.id, Match.user2_id), else_=Match.user1_id,
    )).join(Profile, Profile.user_id == peer.id).filter(
        Match.is_active.is_(True), or_(Match.user1_id == viewer.id, Match.user2_id == viewer.id),
        peer.campus_id == viewer.campus_id, peer.is_active.is_(True), peer.is_verified.is_(True),
        peer.is_suspended.is_(False), peer.age_verified_18_plus.is_(True), peer.birth_date <= cutoff,
        Profile.onboarding_completed.is_(True), ~blocked,
    )


def get_user_match(db: Session, match_id: int, user_id: int) -> Match:
    viewer = db.get(User, user_id)
    if 0 < match_id < 2**63 and chat_enabled(viewer):
        match = eligible_matches(db, viewer).filter(Match.id == match_id).first()
        if match:
            return match
    raise HTTPException(404, "Conversation unavailable.")


def is_hidden(viewer_id: int, message_id=Message.id):
    return exists().where(HiddenMessage.message_id == message_id, HiddenMessage.user_id == viewer_id)


def visible_message(db: Session, match_id: int, message_id: int, viewer_id: int) -> Message:
    if 0 < message_id < 2**63:
        message = db.query(Message).filter(Message.match_id == match_id, Message.id == message_id,
                                           ~is_hidden(viewer_id)).first()
        if message:
            return message
    raise HTTPException(404, "Message unavailable.")


def can_edit(message: Message, now: datetime) -> bool:
    return (not message.withdrawn_at and message.message_type in {"text", "icebreaker"}
            and now < aware(message.created_at) + timedelta(minutes=settings.CHAT_EDIT_MINUTES))


def can_withdraw(message: Message, now: datetime) -> bool:
    return not message.withdrawn_at and now < aware(message.created_at) + timedelta(hours=settings.CHAT_WITHDRAW_HOURS)


def message_preview(message: Message) -> str:
    if message.withdrawn_at:
        return "Message removed"
    if message.message_type == "voice":
        return "Voice message"
    return message.content


def message_outputs(db: Session, items: list[Message], viewer: User, partner: Profile) -> list[MessageOut]:
    if not items:
        return []
    now = utcnow()
    ids = [row.id for row in items if not row.withdrawn_at]
    from app.services.moments import reply_contexts
    from app.services.music_shares import share_outputs
    contexts = reply_contexts(db, viewer, ids, now)
    music = share_outputs(db, ids, viewer.id, now, match_id=items[0].match_id)
    reply_ids = {row.reply_to_id for row in items if row.reply_to_id and not row.withdrawn_at}
    replies = {}
    if reply_ids:
        replies = {row.id: row for row in db.query(Message).filter(
            Message.id.in_(reply_ids), Message.match_id == items[0].match_id,
            Message.withdrawn_at.is_(None), ~is_hidden(viewer.id),
        )}
    voices = dict(db.query(ChatVoice.message_id, ChatVoice.duration_ms).filter(
        ChatVoice.message_id.in_(ids), ChatVoice.expires_at > now,
    )) if any(row.message_type == "voice" and not row.withdrawn_at for row in items) else {}
    profile_contexts = {}
    context_rows = [(row.id, row.profile_context_json) for row in items
                    if row.profile_context_json and not row.withdrawn_at]
    allowed_owners = {viewer.id, partner.user_id}
    owner_ids = {context.get("owner_id") for _, context in context_rows
                 if isinstance(context, dict) and context.get("owner_id") in allowed_owners}
    profiles = {profile.user_id: profile for profile in db.query(Profile).filter(Profile.user_id.in_(owner_ids))} if owner_ids else {}
    for message_id, context in context_rows:
        if not isinstance(context, dict) or context.get("kind") not in {"photo", "prompt"}:
            continue
        owner = profiles.get(context.get("owner_id"))
        label, image_url, unavailable = "Profile content unavailable", None, True
        if owner and context["kind"] == "photo":
            photo = next((item for item in owner.photos_json or [] if item.get("id") == context.get("ref")), None)
            if photo:
                label, image_url, unavailable = "Photo they liked", photo.get("thumb_url") or photo.get("url"), False
        elif owner and context["kind"] == "prompt":
            prompt = next((item for item in owner.prompts_json or [] if item.get("question") == context.get("ref")), None)
            if prompt:
                label, unavailable = prompt.get("question", "Profile prompt"), False
        profile_contexts[message_id] = {"kind": context["kind"], "label": label,
                                        "image_url": image_url, "unavailable": unavailable}
    reactions = {}
    mine_reacted = {}
    for message_id, user_id, emoji in db.query(MessageReaction.message_id, MessageReaction.user_id, MessageReaction.emoji).filter(
        MessageReaction.message_id.in_(ids),
    ):
        counts = reactions.setdefault(message_id, {})
        counts[emoji] = counts.get(emoji, 0) + 1
        if user_id == viewer.id:
            mine_reacted[message_id] = emoji

    results = []
    for row in items:
        mine = row.sender_id == viewer.id
        withdrawn = row.withdrawn_at is not None
        duration = voices.get(row.id)
        quote = None
        if row.reply_to_id and not withdrawn:
            original = replies.get(row.reply_to_id)
            quote = MessageQuote(id=row.reply_to_id)
            if original:
                quote = MessageQuote(id=original.id, sender_id=original.sender_id,
                                     content=message_preview(original)[:120], message_type=original.message_type)
        results.append(MessageOut(
            id=row.id, match_id=row.match_id, sender_id=row.sender_id, client_id=row.client_id if mine else None,
            content="" if withdrawn else row.content, message_type="removed" if withdrawn else row.message_type,
            created_at=row.created_at, edited_at=None if withdrawn else row.edited_at, withdrawn=withdrawn,
            is_read=mine and not withdrawn and row.receipt_shared
            and viewer.profile.show_read_receipts and partner.show_read_receipts,
            reply=quote, opening_question=None if withdrawn else row.opening_question,
            moment_context=contexts.get(row.id),
            profile_context=profile_contexts.get(row.id),
            music=music.get(row.id),
            duration_ms=duration, voice_url=f"/uploads/chat-voice/{row.match_id}/{row.id}" if duration else None,
            reactions=reactions.get(row.id, {}), my_reaction=mine_reacted.get(row.id),
            can_edit=mine and can_edit(row, now), can_withdraw=mine and can_withdraw(row, now),
        ))
    return results


def send_digest(content: str | bytes, message_type: str, reply_to: int | None, opening_id: str | None = None) -> str:
    body = content.encode() if isinstance(content, str) else content
    metadata = json.dumps([message_type, reply_to, opening_id, sha256(body).hexdigest()]).encode()
    return digest(settings.SECRET_KEY.encode(), metadata, "sha256").hex()


def settings_output(row: ConversationSettings | None) -> dict:
    return {
        "muted": bool(row and row.muted), "archived": bool(row and row.archived),
        "marked_unread": bool(row and row.marked_unread), "reminder_hours": row.reminder_hours if row else None,
    }


def private_intro(row: ChatPreferences | None) -> dict:
    return {"opening_moves": row.opening_moves if row else [], "match_note": row.match_note if row else None}


def chat_profile_visible(db: Session, viewer: User, other: Profile) -> bool:
    return not (viewer.profile.is_paused or other.is_paused) and (
        not other.is_incognito or bool(db.query(Swipe.id).filter(
            Swipe.from_user_id == other.user_id, Swipe.to_user_id == viewer.id,
            Swipe.action.in_(("like", "super_note")),
        ).first())
    )


def chat_starters(db: Session, viewer: User, other: Profile) -> list[str]:
    from app.services.features import availability
    mine = viewer.profile
    suggestions = []
    if chat_profile_visible(db, viewer, other):
        music = (list(dict.fromkeys(item for _, item in shared_music_taste(mine, other)))
                 if availability(db, viewer.campus_id)["music_chemistry"] else [])
        if music:
            suggestions.append(f"What would you recommend to someone who also likes {music[0]}?")
        hobbies = normalize(public_attributes(mine).get("hobbies", []))
        shared = list(dict.fromkeys(item for item in public_attributes(other).get("hobbies", [])
                                    if item.casefold().strip() in hobbies))
        if shared:
            suggestions.append(f"Since we both like {shared[0].lower()}, what got you into it?")
        if shared_answer(other, daily_window(zone=campus_timezone(viewer.campus.timezone_name))[0]):
            suggestions.append("I saw your Daily Question answer. What made you think of it?")
        prompts = other.prompts_json or []
        if prompts and (question := prompts[0].get("question")):
            suggestions.append(f"I saw this prompt on your profile: “{question}” Can I hear the story behind it?")
        first_dates = public_attributes(mine).get("first_date", [])
        other_dates = public_attributes(other).get("first_date", [])
        common = [item for item in other_dates if item.casefold().strip() in normalize(first_dates)]
        if common:
            suggestions.append(f"We both picked {common[0].lower()} for a first date. What would yours look like?")
        my_interest = aliased(EventInterest)
        their_interest = aliased(EventInterest)
        peer = db.get(User, other.user_id)
        events = db.query(CampusEvent.title, my_interest.intention, their_interest.intention).join(
            my_interest, my_interest.event_id == CampusEvent.id,
        ).join(
            their_interest, their_interest.event_id == CampusEvent.id,
        ).filter(CampusEvent.campus_id == viewer.campus_id, CampusEvent.status == "published",
                 CampusEvent.ends_at > utcnow(), my_interest.user_id == viewer.id, my_interest.discoverable.is_(True),
                 their_interest.user_id == other.user_id, their_interest.discoverable.is_(True),
                 or_(my_interest.intention == their_interest.intention, my_interest.intention == "either",
                     their_interest.intention == "either")).order_by(CampusEvent.starts_at, CampusEvent.id).limit(3)
        if campus_visible(viewer) and campus_visible(peer):
            allowed = {intent for intent in ("friendship", "dating") if pair_allowed(db, viewer, peer, intent)}
            if allowed:
                for title, mine_intent, their_intent in events:
                    if any(agrees(mine_intent, option) and agrees(their_intent, option) for option in allowed):
                        suggestions.append(f"What part of {title} are you looking forward to?")
                        break
    suggestions += ["What's your favourite place on campus?", "What's currently on your playlist?",
                    "What's your ideal AfterClass plan?"]
    return [*list(dict.fromkeys(suggestions))[:5], "Coffee after lectures?"]


def schedule_reminder(db: Session, match_id: int, user_id: int) -> None:
    row = db.get(ConversationSettings, (match_id, user_id))
    if row:
        row.reminder_due_at = utcnow() + timedelta(hours=row.reminder_hours) if row.reminder_hours else None


def due_reminders(db: Session, now: datetime) -> list[int]:
    chat_write(db)
    rows = db.query(ConversationSettings).filter(
        ConversationSettings.reminder_due_at <= now,
    ).order_by(ConversationSettings.reminder_due_at).limit(100).all()
    if not rows:
        db.commit()
        return []
    matches = {match.id: match for match in db.query(Match).filter(
        Match.id.in_({row.match_id for row in rows}), Match.is_active.is_(True),
    )}
    users = {user_id for match in matches.values() for user_id in (match.user1_id, match.user2_id)}
    accounts = {user.id: user for user in db.query(User).options(selectinload(User.profile), selectinload(User.campus))
                .filter(User.id.in_(users))}
    blocked = set(db.query(Block.blocker_id, Block.blocked_id).filter(
        Block.blocker_id.in_(users), Block.blocked_id.in_(users),
    ).all())
    keys = [(row.match_id, row.user_id) for row in rows]
    last_visible = db.query(
        ConversationSettings.match_id.label("match_id"), ConversationSettings.user_id.label("user_id"),
        func.max(Message.id).label("message_id"),
    ).join(Message, Message.match_id == ConversationSettings.match_id).filter(
        tuple_(ConversationSettings.match_id, ConversationSettings.user_id).in_(keys),
        Message.withdrawn_at.is_(None), ~is_hidden(ConversationSettings.user_id),
    ).group_by(ConversationSettings.match_id, ConversationSettings.user_id).subquery()
    latest = {(match_id, user_id): sender_id for match_id, user_id, sender_id in db.query(
        last_visible.c.match_id, last_visible.c.user_id, Message.sender_id,
    ).join(Message, Message.id == last_visible.c.message_id)}
    recipients = set()
    for row in rows:
        row.reminder_due_at = None
        if row.muted or row.archived or not row.reminder_hours:
            continue
        match = matches.get(row.match_id)
        if not match or row.user_id not in (match.user1_id, match.user2_id):
            continue
        viewer = accounts.get(row.user_id)
        peer = accounts.get(partner_id(match, row.user_id))
        if not (chat_enabled(viewer) and chat_enabled(peer) and viewer.campus_id == peer.campus_id):
            continue
        if ((viewer.id, peer.id) in blocked or (peer.id, viewer.id) in blocked
                or viewer.profile.is_paused or peer.profile.is_paused
                or not preferences(viewer.profile)["conversation_reminder"]):
            continue
        if latest.get((match.id, viewer.id)) != peer.id:
            continue
        db.add(Notification(user_id=row.user_id, type="conversation_reminder", title="Conversation reminder",
                            body="You can revisit this chat whenever it suits you.", link=f"/chat/{row.match_id}"))
        recipients.add(row.user_id)
    db.commit()
    return sorted(recipients)


def cleanup_chat(db: Session, now: datetime) -> dict[str, int]:
    voice = db.execute(delete(ChatVoice).where(ChatVoice.expires_at <= now)).rowcount
    evidence = db.execute(delete(ChatReportEvidence).where(ChatReportEvidence.expires_at <= now)).rowcount
    return {"expired_chat_voice": voice, "expired_chat_evidence": evidence}


def export_chat(db: Session, owner: User, before_id: int | None = None) -> dict:
    query = db.query(Message).filter(Message.sender_id == owner.id, Message.withdrawn_at.is_(None),
                                     ~is_hidden(owner.id))
    if before_id is not None:
        query = query.filter(Message.id < before_id)
    rows = query.order_by(Message.id.desc()).limit(101).all()
    data = rows[:100]
    voices = dict(db.query(ChatVoice.message_id, ChatVoice.duration_ms).filter(
        ChatVoice.message_id.in_([row.id for row in data if row.message_type == "voice"]),
        ChatVoice.expires_at > utcnow(),
    ))
    visible_matches = {row[0] for row in eligible_matches(db, owner).with_entities(Match.id).filter(
        Match.id.in_([row.match_id for row in data if row.id in voices]),
    )} if voices and chat_enabled(owner) else set()
    return {
        "preferences": private_intro(db.get(ChatPreferences, owner.id)),
        "sent": [{
            "id": row.id, "conversation_id": row.match_id, "kind": row.message_type,
            "content": row.content, "opening_question": row.opening_question,
            "sent_at": row.created_at.isoformat(), "edited_at": row.edited_at.isoformat() if row.edited_at else None,
            "duration_ms": voices.get(row.id),
            "voice_download": f"/uploads/chat-voice/{row.match_id}/{row.id}"
            if row.id in voices and row.match_id in visible_matches else None,
        } for row in data],
        "next_before_id": data[-1].id if len(rows) > len(data) else None,
    }
